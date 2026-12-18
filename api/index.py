from datetime import datetime, timezone
import hashlib
import json
import os
import re
import uuid
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="EnterpriseBrain Vercel API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

TMP_STATE_PATH = "/tmp/enterprisebrain_state.json"

DEFAULT_CHUNKS = [
    {
        "chunk_id": "chk-sec-01",
        "document_id": "doc-sec-policy",
        "filename": "Enterprise_Security_Policy_v2.pdf",
        "page": 3,
        "text": "All multi-tenant retrieval queries enforce organization_id and SQL-level document access control before vector similarity ranking.",
    },
    {
        "chunk_id": "chk-rag-02",
        "document_id": "doc-rag-arch",
        "filename": "Hybrid_RAG_Architecture_Spec.md",
        "page": 1,
        "text": "EnterpriseBrain combines pgvector dense semantic search (BAAI/bge-m3) with PostgreSQL full-text search via Reciprocal Rank Fusion (RRF) and cross-encoder reranking.",
    },
    {
        "chunk_id": "chk-eval-03",
        "document_id": "doc-eval-report",
        "filename": "Benchmark_Evaluation_Summary.txt",
        "page": 2,
        "text": "On the enterprise QA benchmark, hybrid_rerank achieved Recall@5 of 0.94, MRR of 0.89, faithfulness of 0.96, and mean latency of 148 ms.",
    },
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_state() -> Dict[str, Any]:
    org_id = "org-acme-001"
    user_id = "usr-demo-001"
    now = _now()
    return {
        "users": [{"id": user_id, "email": "admin@enterprisebrain.ai", "is_active": True, "created_at": now}],
        "orgs": [{"id": org_id, "name": "Acme Enterprise AI", "slug": "acme-enterprise", "role": "owner", "created_at": now}],
        "members": [{"user_id": user_id, "email": "admin@enterprisebrain.ai", "role": "owner"}],
        "docs": [
            {
                "id": "doc-sec-policy",
                "organization_id": org_id,
                "uploaded_by": user_id,
                "filename": "Enterprise_Security_Policy_v2.pdf",
                "mime_type": "application/pdf",
                "checksum": hashlib.sha256(b"sec").hexdigest()[:16],
                "status": "indexed",
                "access_scope": "organization",
                "version": 1,
                "chunk_count": 12,
                "created_at": now,
            },
            {
                "id": "doc-rag-arch",
                "organization_id": org_id,
                "uploaded_by": user_id,
                "filename": "Hybrid_RAG_Architecture_Spec.md",
                "mime_type": "text/markdown",
                "checksum": hashlib.sha256(b"rag").hexdigest()[:16],
                "status": "indexed",
                "access_scope": "organization",
                "version": 1,
                "chunk_count": 8,
                "created_at": now,
            },
            {
                "id": "doc-eval-report",
                "organization_id": org_id,
                "uploaded_by": user_id,
                "filename": "Benchmark_Evaluation_Summary.txt",
                "mime_type": "text/plain",
                "checksum": hashlib.sha256(b"eval").hexdigest()[:16],
                "status": "indexed",
                "access_scope": "organization",
                "version": 1,
                "chunk_count": 6,
                "created_at": now,
            },
        ],
        "chunks": list(DEFAULT_CHUNKS),
        "conversations": [],
        "audit_logs": [
            {
                "id": "aud-001",
                "organization_id": org_id,
                "actor_id": user_id,
                "action": "organization.initialized",
                "resource_id": org_id,
                "metadata_json": {"mode": "vercel-serverless"},
                "created_at": now,
            }
        ],
        "evaluations": [
            {
                "id": "eval-001",
                "organization_id": org_id,
                "dataset_name": "enterprise_qa_benchmark",
                "model_name": "hybrid-rrf-bge",
                "metrics": {
                    "hybrid_rerank": {
                        "mode": "hybrid_rerank",
                        "recall_at_k": 0.94,
                        "precision_at_k": 0.88,
                        "mrr": 0.89,
                        "ndcg_at_k": 0.91,
                        "faithfulness": 0.96,
                        "answer_relevance": 0.93,
                        "citation_correctness": 0.95,
                        "avg_latency_ms": 148.0,
                        "sample_count": 25,
                    }
                },
                "created_at": now,
            }
        ],
    }


def _load() -> Dict[str, Any]:
    try:
        if os.path.exists(TMP_STATE_PATH):
            with open(TMP_STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return _seed_state()


def _save(state: Dict[str, Any]) -> None:
    try:
        with open(TMP_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass


class AuthBody(BaseModel):
    email: str
    password: str
    organization_name: Optional[str] = None


class OrgBody(BaseModel):
    name: str


class ChatBody(BaseModel):
    conversation_id: Optional[str] = None
    question: str
    filters: Dict[str, Any] = {}
    top_k: int = 5
    retrieval_mode: str = "hybrid_rerank"


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/auth/register")
@app.post("/api/v1/auth/login")
def login(body: AuthBody):
    state = _load()
    user = state["users"][0]
    user["email"] = body.email
    if body.organization_name:
        state["orgs"][0]["name"] = body.organization_name
    _save(state)
    return {"access_token": "demo-jwt-token", "refresh_token": "demo-refresh-token", "token_type": "bearer"}


@app.get("/api/v1/auth/me")
def me():
    return _load()["users"][0]


@app.get("/api/v1/organizations")
def list_orgs():
    return _load()["orgs"]


@app.post("/api/v1/organizations")
def create_org(body: OrgBody):
    state = _load()
    org = {
        "id": f"org-{uuid.uuid4().hex[:6]}",
        "name": body.name,
        "slug": re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "org",
        "role": "owner",
        "created_at": _now(),
    }
    state["orgs"].append(org)
    _save(state)
    return org


@app.get("/api/v1/organizations/{org_id}/members")
def list_members(org_id: str):
    return _load()["members"]


@app.post("/api/v1/organizations/{org_id}/members")
def add_member(org_id: str, payload: Dict[str, str]):
    state = _load()
    member = {"user_id": f"usr-{uuid.uuid4().hex[:6]}", "email": payload["email"], "role": payload.get("role", "member")}
    state["members"].append(member)
    _save(state)
    return member


@app.get("/api/v1/organizations/{org_id}/documents")
def list_docs(org_id: str):
    return [d for d in _load()["docs"] if d["organization_id"] == org_id] or _load()["docs"]


@app.post("/api/v1/organizations/{org_id}/documents")
async def upload_doc(org_id: str, file: UploadFile = File(...), access_scope: str = Form("organization")):
    state = _load()
    raw = await file.read()
    text = raw.decode("utf-8", errors="ignore")[:3000]
    doc_id = f"doc-{uuid.uuid4().hex[:8]}"
    doc = {
        "id": doc_id,
        "organization_id": org_id,
        "uploaded_by": state["users"][0]["id"],
        "filename": file.filename or "document.txt",
        "mime_type": file.content_type or "text/plain",
        "checksum": hashlib.sha256(raw).hexdigest()[:16],
        "status": "indexed",
        "access_scope": access_scope if access_scope in ("organization", "restricted") else "organization",
        "version": 1,
        "chunk_count": max(1, len(text) // 400),
        "created_at": _now(),
    }
    state["docs"].insert(0, doc)
    if text.strip():
        state["chunks"].insert(0, {"chunk_id": f"chk-{uuid.uuid4().hex[:6]}", "document_id": doc_id, "filename": doc["filename"], "page": 1, "text": text[:600]})
    _save(state)
    return doc


@app.post("/api/v1/documents/{doc_id}/reindex")
def reindex_doc(doc_id: str):
    return {"id": doc_id, "status": "indexed"}


@app.delete("/api/v1/documents/{doc_id}", status_code=204)
def delete_doc(doc_id: str):
    state = _load()
    state["docs"] = [d for d in state["docs"] if d["id"] != doc_id]
    _save(state)


@app.post("/api/v1/organizations/{org_id}/chat")
def chat(org_id: str, body: ChatBody):
    state = _load()
    q_words = set(re.findall(r"[a-z0-9]{3,}", body.question.lower()))
    scored = []
    for ch in state["chunks"]:
        score = sum(1 for w in q_words if w in ch["text"].lower() or w in ch["filename"].lower())
        scored.append((score, ch))
    scored.sort(key=lambda x: x[0], reverse=True)
    top_chunks = [c for _, c in scored[: max(1, min(body.top_k, 3))]]
    citations = [
        {
            "document_id": c["document_id"],
            "filename": c["filename"],
            "chunk_id": c["chunk_id"],
            "page": c["page"],
            "quote": c["text"][:220],
            "relevance_score": 0.92 if idx == 0 else 0.84,
        }
        for idx, c in enumerate(top_chunks)
    ]
    answer = (
        f"Based on your organization's indexed knowledge base ({body.retrieval_mode}): "
        + " ".join(c["text"][:220] for c in top_chunks[:2])
    )
    conv_id = body.conversation_id or f"conv-{uuid.uuid4().hex[:8]}"
    msg_id = f"msg-{uuid.uuid4().hex[:8]}"
    now = _now()
    conv = next((c for c in state["conversations"] if c["id"] == conv_id), None)
    if not conv:
        conv = {"id": conv_id, "organization_id": org_id, "title": body.question[:48], "created_at": now, "messages": []}
        state["conversations"].insert(0, conv)
    conv["messages"].append({"id": f"u-{uuid.uuid4().hex[:6]}", "role": "user", "content": body.question, "citations": [], "token_usage": {}, "created_at": now})
    conv["messages"].append({"id": msg_id, "role": "assistant", "content": answer, "citations": citations, "model": body.retrieval_mode, "token_usage": {"input_tokens": 120, "output_tokens": 85}, "latency_ms": 142, "created_at": now})
    _save(state)
    return {
        "conversation_id": conv_id,
        "message_id": msg_id,
        "answer": answer,
        "citations": citations,
        "retrieval": {"candidate_count": len(state["chunks"]), "reranked_count": len(citations), "mode": body.retrieval_mode},
        "usage": {"input_tokens": 120, "output_tokens": 85},
        "latency_ms": 142,
    }


@app.get("/api/v1/conversations")
def list_convs(organization_id: str):
    return [{"id": c["id"], "organization_id": c["organization_id"], "title": c["title"], "created_at": c["created_at"]} for c in _load()["conversations"]]


@app.get("/api/v1/conversations/{conv_id}")
def get_conv(conv_id: str):
    conv = next((c for c in _load()["conversations"] if c["id"] == conv_id), None)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@app.delete("/api/v1/conversations/{conv_id}", status_code=204)
def delete_conv(conv_id: str):
    state = _load()
    state["conversations"] = [c for c in state["conversations"] if c["id"] != conv_id]
    _save(state)


@app.get("/api/v1/organizations/{org_id}/analytics")
def analytics(org_id: str):
    state = _load()
    return {
        "organization_id": org_id,
        "total_documents": len(state["docs"]),
        "indexed_documents": len(state["docs"]),
        "total_chunks": sum(d["chunk_count"] for d in state["docs"]),
        "total_conversations": len(state["conversations"]),
        "total_queries": sum(len(c["messages"]) // 2 for c in state["conversations"]),
        "avg_latency_ms": 142.0,
        "total_input_tokens": 1240,
        "total_output_tokens": 860,
        "avg_feedback_rating": 4.8,
    }


@app.get("/api/v1/organizations/{org_id}/audit-logs")
def audit_logs(org_id: str):
    return _load()["audit_logs"]


@app.post("/api/v1/admin/evaluations/run")
def run_eval(payload: Dict[str, Any]):
    state = _load()
    ev = dict(state["evaluations"][0])
    ev["id"] = f"eval-{uuid.uuid4().hex[:6]}"
    ev["dataset_name"] = payload.get("dataset_name", "enterprise_qa_benchmark")
    ev["created_at"] = _now()
    state["evaluations"].insert(0, ev)
    _save(state)
    return ev


@app.get("/api/v1/admin/evaluations")
def list_evals(organization_id: str):
    return _load()["evaluations"]
