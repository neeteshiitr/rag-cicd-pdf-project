import os
import time

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import (CONTENT_TYPE_LATEST, Counter, Gauge, Histogram,
                               generate_latest)
from pydantic import BaseModel, Field

from app.rag import RAGEngine

DOCS_DIR = os.getenv("DOCS_DIR", os.path.join(os.path.dirname(__file__), "..", "data", "docs"))
VERSION = os.getenv("APP_VERSION", "dev")

REQUESTS = Counter("rag_requests_total", "RAG queries", ["status"])
NO_ANSWER = Counter("rag_no_answer_total", "Queries with no confident answer")
LATENCY = Histogram("rag_latency_seconds", "Query latency",
                    buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5))
TOP_SCORE = Histogram("rag_top_score", "Top retrieval similarity",
                      buckets=(.05, .1, .2, .3, .5, .7, .9, 1))
CHUNKS = Gauge("rag_index_chunks", "Chunks in index")
INFO = Gauge("rag_build_info", "Build info", ["version"])

app = FastAPI(title="RAG CI/CD Demo", version=VERSION)
engine = RAGEngine(DOCS_DIR)
CHUNKS.set(engine.load())
INFO.labels(version=VERSION).set(1)


class Query(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    k: int = Field(3, ge=1, le=10)


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION, "chunks": len(engine.chunks)}


@app.post("/query")
def query(q: Query):
    start = time.perf_counter()
    try:
        result = engine.answer(q.question, q.k)
    except Exception:
        REQUESTS.labels("error").inc()
        raise HTTPException(500, "Query processing failed")
    LATENCY.observe(time.perf_counter() - start)
    TOP_SCORE.observe(result["top_score"])
    REQUESTS.labels("ok").inc()
    if not result["answered"]:
        NO_ANSWER.inc()
    return result


@app.post("/reindex")
def reindex(x_admin_token: str | None = Header(default=None)):
    expected = os.getenv("ADMIN_TOKEN")
    if not expected:
        raise HTTPException(503, "Reindexing is disabled: ADMIN_TOKEN is not configured")
    if not x_admin_token or x_admin_token != expected:
        raise HTTPException(401, "Unauthorized")
    n = engine.load()
    CHUNKS.set(n)
    return {"chunks": n}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


STATIC = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))
