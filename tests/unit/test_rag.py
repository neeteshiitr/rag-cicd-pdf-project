import os

from fastapi.testclient import TestClient

from app.main import app
from app.rag import RAGEngine, chunk_text

DOCS = os.path.join(os.path.dirname(__file__), "..", "..", "data", "docs")
client = TestClient(app)


def test_chunking_overlap():
    chunks = chunk_text(" ".join(str(i) for i in range(100)), size=30, overlap=10)
    assert len(chunks) >= 4
    assert chunks[0].split()[-10:] == chunks[1].split()[:10]


def test_retrieval_finds_right_doc():
    e = RAGEngine(DOCS)
    e.load()
    top = e.retrieve("How does Puppet fix configuration drift?", 1)[0][0]
    assert top.source == "puppet.md"


def test_unknown_question_declines():
    e = RAGEngine(DOCS)
    e.load()
    assert e.answer("zxqv blorf quux")["answered"] is False


def test_health_and_query_api():
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/query", json={"question": "What does Selenium WebDriver do?"})
    assert r.status_code == 200 and r.json()["sources"]


def test_validation():
    assert client.post("/query", json={"question": "a"}).status_code == 422


def test_metrics_exposed():
    client.post("/query", json={"question": "What is Prometheus?"})
    body = client.get("/metrics").text
    assert "rag_requests_total" in body and "rag_latency_seconds_bucket" in body


def test_empty_reindex_clears_previous_index(tmp_path):
    e = RAGEngine(DOCS)
    assert e.load() > 0
    empty = tmp_path / "empty"
    empty.mkdir()
    e.docs_dir = str(empty)
    assert e.load() == 0
    assert e.matrix is None
    assert e.retrieve("anything") == []


def test_reindex_requires_admin_token(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert client.post("/reindex").status_code == 503
    monkeypatch.setenv("ADMIN_TOKEN", "test-secret")
    assert client.post("/reindex").status_code == 401
    response = client.post("/reindex", headers={"X-Admin-Token": "test-secret"})
    assert response.status_code == 200


def test_pdf_is_extracted_and_indexed(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import app.rag as rag_module

    pdf_path = tmp_path / "guide.pdf"
    pdf_path.write_bytes(b"%PDF-test")
    fake_reader = SimpleNamespace(
        is_encrypted=False,
        pages=[SimpleNamespace(extract_text=lambda: (
            "Kubernetes deployment uses rolling updates to release application versions."
        ))],
    )
    monkeypatch.setattr(rag_module, "PdfReader", lambda path: fake_reader)

    engine = RAGEngine(str(tmp_path))
    assert engine.load() > 0
    hits = engine.retrieve("How are application versions released?", 1)
    assert hits and hits[0][0].source == "guide.pdf"
    assert "rolling updates" in hits[0][0].text


def test_text_and_markdown_documents_remain_supported(tmp_path):
    (tmp_path / "notes.txt").write_text(
        "Terraform provisions infrastructure using declarative configuration.", encoding="utf-8"
    )
    (tmp_path / "notes.md").write_text(
        "Ansible automates configuration management across servers.", encoding="utf-8"
    )
    engine = RAGEngine(str(tmp_path))
    engine.load()
    assert {chunk.source for chunk in engine.chunks} == {"notes.txt", "notes.md"}


def test_empty_or_image_only_pdf_is_skipped(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import app.rag as rag_module

    (tmp_path / "scanned.pdf").write_bytes(b"%PDF-test")
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[
        SimpleNamespace(extract_text=lambda: "")
    ])
    monkeypatch.setattr(rag_module, "PdfReader", lambda path: fake_reader)
    engine = RAGEngine(str(tmp_path))
    assert engine.load() == 0
    assert engine.retrieve("anything") == []


def test_chunk_parameters_are_validated():
    import pytest
    with pytest.raises(ValueError):
        chunk_text("some text", size=10, overlap=10)
