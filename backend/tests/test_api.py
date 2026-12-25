from __future__ import annotations

import os
import tempfile

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["LIVE_PROVIDERS_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402
from app.services.verify import detect_identifier, extract_identifier_from_pdf_bytes  # noqa: E402


def _register_and_verify(client: TestClient, email: str, name: str) -> str:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "name": name, "password": "strong-password-123"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    v_tok = reg.json()["dev_verification_token"]
    assert v_tok
    ver = client.post("/api/auth/verify-email", json={"token": v_tok})
    assert ver.status_code == 200
    assert ver.json()["email_verified"] is True
    # Public UserOut must never leak email.
    assert "email" not in ver.json()
    return token


def test_health_and_rules() -> None:
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

        rules = client.get("/api/rules")
        assert rules.status_code == 200
        data = rules.json()
        assert len(data) >= 1
        assert "ai_disclosure" in data[0]["rules"]
        assert "privacy" in data[0]["rules"]


def test_identifier_detection_and_pdf_extract() -> None:
    assert detect_identifier("https://doi.org/10.1038/s41586-020-2649-2") == ("10.1038/s41586-020-2649-2", "doi")
    assert detect_identifier("https://arxiv.org/abs/1706.03762") == ("1706.03762", "arxiv")
    assert detect_identifier("1706.03762") == ("1706.03762", "arxiv")
    assert detect_identifier("Attention Is All You Need") == ("Attention Is All You Need", "title")
    eid, etype, sha = extract_identifier_from_pdf_bytes(b"%PDF-1.4\nDOI: 10.1038/s41586-020-2649-2\n")
    assert (eid, etype) == ("10.1038/s41586-020-2649-2", "doi")
    assert len(sha) == 64


def test_verify_by_partial_name_and_related_papers() -> None:
    with TestClient(app) as client:
        res = client.post("/api/papers/verify", json={"query": "NumPy array programming", "use_live": False})
        assert res.status_code == 201
        src = res.json()["source_status_block"]
        paper_id = res.json()["id"]
        assert src["title"] == "Array programming with NumPy"
        assert src["abstract"] and "NumPy" in src["abstract"]
        assert "Genuine peer-reviewed" in src["genuineness_verdict"]
        assert src["title_match_note"] and "Strong title match" in src["title_match_note"]
        assert len(src["reading_instructions"]) >= 5
        assert src["exact_google_scholar_url"] and "scholar.google.com" in src["exact_google_scholar_url"]

        rel = client.get(f"/api/papers/{paper_id}/related?use_live=false")
        assert rel.status_code == 200
        items = rel.json()
        assert len(items) >= 1
        assert all(i["identifier"] != "10.1038/s41586-020-2649-2" for i in items)


def test_step1_verify_three_separate_blocks_and_statuses() -> None:
    with TestClient(app) as client:
        r_peer = client.post("/api/papers/verify", json={"query": "10.1038/s41586-020-2649-2"})
        assert r_peer.status_code == 201
        body = r_peer.json()
        # Must expose three strictly separate blocks.
        assert set(body.keys()) == {"id", "source_status_block", "community_votes_block", "discussions_block"}
        assert body["source_status_block"]["source_status"] == "peer_reviewed"
        assert "not that its findings are scientifically proven" in body["source_status_block"]["disclaimer"]
        assert "scholar.google.com" in body["source_status_block"]["google_scholar_url"]
        assert len(body["source_status_block"]["checks"]) == 5

        r_pre = client.post("/api/papers/verify", json={"query": "https://arxiv.org/abs/1706.03762"})
        assert r_pre.json()["source_status_block"]["source_status"] == "preprint"

        r_ret = client.post("/api/papers/verify", json={"query": "10.1016/s0140-6736(97)11096-0"})
        assert r_ret.json()["source_status_block"]["source_status"] == "retracted"

        r_miss = client.post("/api/papers/verify", json={"query": "https://example.invalid/no-such-paper"})
        assert r_miss.json()["source_status_block"]["source_status"] == "not_found"


def test_upload_proof_reviews_votes_comments_and_isolation() -> None:
    with TestClient(app) as client:
        user_token = _register_and_verify(client, "alice@example.com", "Alice")
        headers = {"Authorization": f"Bearer {user_token}"}

        # Unverified upload stays 'unverified' until Step 1 matches.
        up = client.post(
            "/api/papers/upload",
            data={"proof_url": "https://example.org/preprint-draft-99", "title": "Draft Study"},
            files={"file": ("draft.pdf", b"%PDF-1.4\nDraft without DOI\n", "application/pdf")},
            headers=headers,
        )
        assert up.status_code == 201
        paper_id = up.json()["id"]
        assert up.json()["source_status_block"]["source_status"] == "unverified"
        assert up.json()["source_status_block"]["pdf_filename"] == "draft.pdf"

        # Step 2: dispute proof with reason + evidence URL.
        pv = client.post(
            f"/api/papers/{paper_id}/proof-votes",
            json={
                "verdict": "dispute",
                "reason": "The linked page returns no author or venue metadata.",
                "evidence_url": "https://example.org/check",
            },
            headers=headers,
        )
        assert pv.status_code == 201
        assert pv.json()["verdict"] == "dispute"

        # Step 3: review without citation is labelled 'opinion', then updated with citation -> 'citation_backed'.
        rev1 = client.post(
            f"/api/papers/{paper_id}/reviews",
            json={"topic": "numerical computing", "relevance": "relevant", "reason": "Helpful overview of methods."},
            headers=headers,
        )
        assert rev1.status_code == 201
        assert rev1.json()["label"] == "opinion"

        rev2 = client.post(
            f"/api/papers/{paper_id}/reviews",
            json={
                "topic": "numerical computing",
                "relevance": "not_relevant",
                "reason": "Cited benchmark contradicts scope claim.",
                "citation_url": "https://doi.org/10.1038/s41586-020-2649-2",
            },
            headers=headers,
        )
        assert rev2.status_code == 201
        assert rev2.json()["label"] == "citation_backed"

        # One review per user per paper, and votes NEVER alter source_status.
        detail = client.get(f"/api/papers/{paper_id}").json()
        assert detail["community_votes_block"]["review_count"] == 1
        assert detail["community_votes_block"]["not_relevant_count"] == 1
        assert detail["source_status_block"]["source_status"] == "unverified"

        # Comment + 1-level reply + block 2nd-level reply.
        c1 = client.post(f"/api/papers/{paper_id}/comments", json={"body": "Top comment"}, headers=headers)
        assert c1.status_code == 201
        c2 = client.post(
            f"/api/papers/{paper_id}/comments",
            json={"body": "First reply", "parent_id": c1.json()["id"]},
            headers=headers,
        )
        assert c2.status_code == 201
        c3 = client.post(
            f"/api/papers/{paper_id}/comments",
            json={"body": "Too deep", "parent_id": c2.json()["id"]},
            headers=headers,
        )
        assert c3.status_code == 400


def test_moderation_public_log_and_appeal() -> None:
    with TestClient(app) as client:
        user_token = _register_and_verify(client, "bob@example.com", "Bob")
        user_headers = {"Authorization": f"Bearer {user_token}"}

        # Seed a moderator directly in DB.
        with SessionLocal() as db:
            mod = User(
                email="mod@example.com",
                name="ModOne",
                password_hash=hash_password("moderator-secret-123"),
                role="moderator",
                email_verified=True,
            )
            db.add(mod)
            db.commit()
            db.refresh(mod)
            mod_token = create_access_token(mod.id, mod.email, mod.role)
        mod_headers = {"Authorization": f"Bearer {mod_token}"}

        paper_id = client.post("/api/papers/verify", json={"query": "1706.03762"}).json()["id"]
        comment_id = client.post(
            f"/api/papers/{paper_id}/comments",
            json={"body": "Spam link comment"},
            headers=user_headers,
        ).json()["id"]

        # Non-moderator blocked.
        assert client.get("/api/moderator/queue", headers=user_headers).status_code == 403

        rep = client.post(
            "/api/reports",
            json={"target_type": "comment", "target_id": comment_id, "rule_slug": "mod-spam-abuse", "reason": "Spam link."},
            headers=user_headers,
        )
        assert rep.status_code == 201

        queue = client.get("/api/moderator/queue", headers=mod_headers).json()
        assert len(queue["reports"]) >= 1

        action = client.post(
            "/api/moderator/actions",
            json={
                "target_type": "comment",
                "target_id": comment_id,
                "action": "hide_comment",
                "rule_slug": "mod-spam-abuse",
                "reason": "Hidden per published rule mod-spam-abuse.",
            },
            headers=mod_headers,
        )
        assert action.status_code == 201
        action_id = action.json()["id"]

        # User appeals, public log shows both action and appeal.
        appeal = client.post(
            "/api/appeals",
            json={"action_id": action_id, "reason": "Link was to a genuine dataset."},
            headers=user_headers,
        )
        assert appeal.status_code == 201

        log = client.get("/api/moderation-log").json()
        matched = next(item for item in log if item["id"] == action_id)
        assert matched["rule_slug"] == "mod-spam-abuse"
        assert len(matched["appeals"]) == 1

        resolved = client.post(
            f"/api/moderator/appeals/{appeal.json()['id']}",
            json={"status": "denied", "moderator_response": "Confirmed unrelated promotional link."},
            headers=mod_headers,
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "denied"
