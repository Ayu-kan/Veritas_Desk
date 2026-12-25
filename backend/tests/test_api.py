from __future__ import annotations

import os
import tempfile

# Use an isolated SQLite DB per test run so dev evidence.db is never polluted.
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["LIVE_PROVIDERS_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.search import canonicalize_url, deduplicate_sources, extract_webpage_content, RawSource  # noqa: E402


def test_health() -> None:
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["database"] == "sqlite"


def test_auth_register_login_me() -> None:
    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"email": "analyst@example.com", "name": "Analyst", "password": "strong-password-123"},
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]

        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "analyst@example.com"

        bad = client.post("/api/auth/login", json={"email": "analyst@example.com", "password": "wrong"})
        assert bad.status_code == 401


def test_research_contradiction_export_and_comment() -> None:
    with TestClient(app) as client:
        res = client.post(
            "/api/research",
            json={"query": "Does coffee consumption improve cardiovascular outcomes?", "use_live": False},
        )
        assert res.status_code == 201
        report = res.json()
        assert report["overall_verdict"] in {"SUPPORTS", "REFUTES", "MIXED"}
        assert len(report["claims"]) >= 1
        assert len(report["claims"][0]["evidence_items"]) >= 1
        assert "[1]" in report["summary"]

        report_id = report["id"]
        saved = client.post(f"/api/reports/{report_id}/save")
        assert saved.status_code == 200
        assert saved.json()["is_saved"] is True

        md = client.get(f"/api/reports/{report_id}/export?fmt=markdown")
        assert md.status_code == 200
        assert "# Research Report:" in md.text

        js = client.get(f"/api/reports/{report_id}/export?fmt=json")
        assert js.status_code == 200
        assert js.json()["id"] == report_id

        claim_id = report["claims"][0]["id"]
        comment = client.post(
            f"/api/claims/{claim_id}/comments",
            json={"body": "Added cohort follow-up.", "author_name": "Reviewer", "stance": "NOTE"},
        )
        assert comment.status_code == 201
        assert comment.json()["author_name"] == "Reviewer"

        source_id = report["claims"][0]["evidence_items"][0]["source"]["id"]
        src = client.get(f"/api/sources/{source_id}")
        assert src.status_code == 200
        assert src.json()["id"] == source_id

        history = client.get("/api/history")
        assert history.status_code == 200
        assert len(history.json()) >= 1


def test_insufficient_evidence_query() -> None:
    with TestClient(app) as client:
        res = client.post(
            "/api/research",
            json={"query": "zxqjv quantum banana teleportation 2099", "use_live": False},
        )
        assert res.status_code == 201
        report = res.json()
        assert report["overall_verdict"] == "NOT_ENOUGH_INFO"
        assert report["retry_count"] == 1


def test_search_utils_dedup_and_extract() -> None:
    assert canonicalize_url("https://www.Example.com/post/?utm_source=x&id=2") == "https://example.com/post?id=2"
    title, body, pub = extract_webpage_content(
        "<html><head><title>Study</title><meta property='article:published_time' content='2024-05-01'/>"
        "<script>bad()</script></head><body><p>Valid finding here.</p></body></html>"
    )
    assert title == "Study"
    assert "Valid finding here." in body
    assert "bad()" not in body
    assert pub == "2024-05-01"

    duped = deduplicate_sources(
        [
            RawSource(title="A", url="https://example.com/a?utm_source=1", provider="web", snippet="x", content="same text"),
            RawSource(title="A copy", url="https://www.example.com/a/", provider="web", snippet="x", content="other"),
            RawSource(title="B", url="https://example.org/b", provider="web", snippet="x", content="same text"),
        ]
    )
    assert len(duped) == 1
