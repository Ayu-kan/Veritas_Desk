from __future__ import annotations

import os
import tempfile
import time

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["LIVE_PROVIDERS_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import BannedEmail, User  # noqa: E402
from app.security import _totp_code, fingerprint_email, generate_totp_secret, hash_password  # noqa: E402
from app.services.verify import detect_identifier, extract_identifier_from_pdf_bytes  # noqa: E402

STRONG_PW = "correct horse battery staple 99"


def _register_verify_and_2fa(client: TestClient, email: str, name: str, role: str = "user") -> tuple[str, int, str, list[str]]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "name": name, "password": STRONG_PW, "accepted_rules": True},
    )
    assert reg.status_code == 201
    v_tok = reg.json()["dev_verification_token"]
    assert v_tok
    ver = client.post("/api/auth/verify-email", json={"token": v_tok})
    assert ver.status_code == 200
    assert "email" not in ver.json()
    user_id = ver.json()["id"]

    if role != "user":
        with SessionLocal() as db:
            u = db.query(User).filter(User.id == user_id).first()
            assert u is not None
            u.role = role
            db.commit()

    # Initial login forces 2FA setup.
    login_res = client.post("/api/auth/login", json={"email": email, "password": STRONG_PW})
    assert login_res.status_code == 200
    assert login_res.json()["status"] == "2fa_setup_required"
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify password stored as Argon2id.
    with SessionLocal() as db:
        u = db.query(User).filter(User.id == user_id).first()
        assert u is not None and u.password_hash.startswith("$argon2id$")

    setup = client.post("/api/account/2fa/setup?method=totp", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = _totp_code(secret, int(time.time()) // 30)
    conf = client.post("/api/account/2fa/confirm", json={"method": "totp", "code": code}, headers=headers)
    assert conf.status_code == 200
    recovery_codes = conf.json()["recovery_codes"]
    assert len(recovery_codes) == 10
    return token, user_id, secret, recovery_codes


def test_health_and_versioned_rules() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        rules = client.get("/api/rules").json()
        versions = {r["version"] for r in rules}
        assert {"1.0", "2.0"}.issubset(versions)


def test_registration_policies_and_non_enumeration() -> None:
    with TestClient(app) as client:
        # Must accept rules.
        r0 = client.post("/api/auth/register", json={"email": "x@example.com", "name": "X", "password": STRONG_PW, "accepted_rules": False})
        assert r0.status_code == 400
        # Disposable email refused.
        r1 = client.post("/api/auth/register", json={"email": "bot@mailinator.com", "name": "Bot", "password": STRONG_PW, "accepted_rules": True})
        assert r1.status_code == 400
        # Common password refused.
        r2 = client.post("/api/auth/register", json={"email": "good@example.com", "name": "G", "password": "password1234", "accepted_rules": True})
        assert r2.status_code == 400
        # Short password refused.
        r3 = client.post("/api/auth/register", json={"email": "good@example.com", "name": "G", "password": "short", "accepted_rules": True})
        assert r3.status_code == 422

        # Register twice -> same generic message, no dev token on duplicate.
        first = client.post("/api/auth/register", json={"email": "dup@example.com", "name": "Dup", "password": STRONG_PW, "accepted_rules": True})
        second = client.post("/api/auth/register", json={"email": "dup@example.com", "name": "Dup", "password": STRONG_PW, "accepted_rules": True})
        assert first.json()["message"] == second.json()["message"]
        assert first.json()["dev_verification_token"] is not None
        assert second.json()["dev_verification_token"] is None


def test_access_requires_verified_2fa_and_paper_checks() -> None:
    with TestClient(app) as client:
        # Visitor cannot use paper APIs.
        assert client.get("/api/papers").status_code == 401
        assert client.post("/api/papers/verify", json={"query": "10.1038/s41586-020-2649-2"}).status_code == 401

        token, _, secret, recovery_codes = _register_verify_and_2fa(client, "reader@example.com", "Reader")
        headers = {"Authorization": f"Bearer {token}"}

        # 2FA login via one-time recovery code works once, fails second time.
        r_login = client.post("/api/auth/login", json={"email": "reader@example.com", "password": STRONG_PW, "recovery_code": recovery_codes[0]})
        assert r_login.status_code == 200 and r_login.json()["status"] == "authenticated"
        r_reuse = client.post("/api/auth/login", json={"email": "reader@example.com", "password": STRONG_PW, "recovery_code": recovery_codes[0]})
        assert r_reuse.status_code == 401

        # Verify paper by partial title, anti-hallucination, and related papers.
        res = client.post("/api/papers/verify", json={"query": "NumPy array programming", "use_live": False}, headers=headers)
        assert res.status_code == 201
        src = res.json()["source_status_block"]
        assert src["title"] == "Array programming with NumPy"
        assert src["abstract"] and "NumPy" in src["abstract"]
        assert len(src["reading_instructions"]) >= 5

        fake = "Aliens built a secret solar base on Mars yesterday with NumPy"
        rf = client.post("/api/papers/verify", json={"query": fake, "use_live": False}, headers=headers)
        assert rf.json()["source_status_block"]["source_status"] == "not_found"
        assert rf.json()["source_status_block"]["title"] == fake
        assert "FALSE / UNVERIFIED" in rf.json()["source_status_block"]["genuineness_verdict"]

        rel = client.get(f"/api/papers/{res.json()['id']}/related?use_live=false", headers=headers)
        assert rel.status_code == 200 and len(rel.json()) >= 1

        # Upload validates PDF magic bytes.
        bad_pdf = client.post(
            "/api/papers/upload",
            data={"proof_url": "https://example.org/p", "title": "Fake"},
            files={"file": ("not.pdf", b"not actually a pdf", "application/pdf")},
            headers=headers,
        )
        assert bad_pdf.status_code == 400

        # Identifier detection helpers.
        assert detect_identifier("https://arxiv.org/abs/1706.03762") == ("1706.03762", "arxiv")
        assert detect_identifier("Attention Is All You Need") == ("Attention Is All You Need", "title")
        eid, etype, sha = extract_identifier_from_pdf_bytes(b"%PDF-1.4\n10.1038/s41586-020-2649-2\n")
        assert (eid, etype) == ("10.1038/s41586-020-2649-2", "doi") and len(sha) == 64

        # Export my data works.
        exp = client.get("/api/account/export", headers=headers)
        assert exp.status_code == 200 and exp.json()["user"]["name"] == "Reader"


def test_password_reset_revokes_sessions() -> None:
    with TestClient(app) as client:
        token, _, _, _ = _register_verify_and_2fa(client, "reset@example.com", "ResetUser")
        headers = {"Authorization": f"Bearer {token}"}
        assert len(client.get("/api/account/sessions", headers=headers).json()) >= 1

        forgot = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
        assert forgot.status_code == 200
        reset_tok = forgot.json()["dev_reset_token"]
        assert reset_tok

        new_pw = "another very strong passphrase 42"
        reset = client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": new_pw})
        assert reset.status_code == 200

        # Old session revoked immediately.
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        # Reset does NOT bypass 2FA.
        login2 = client.post("/api/auth/login", json={"email": "reset@example.com", "password": new_pw})
        assert login2.status_code == 200 and login2.json()["status"] == "2fa_required"


def test_three_alert_rule_appeal_and_permanent_ban() -> None:
    with TestClient(app) as client:
        user_tok, user_id, _, _ = _register_verify_and_2fa(client, "violator@example.com", "Violator")
        mod1_tok, _, _, _ = _register_verify_and_2fa(client, "mod1@example.com", "ModOne", role="moderator")
        mod2_tok, _, _, _ = _register_verify_and_2fa(client, "mod2@example.com", "ModTwo", role="moderator")
        mod1_h = {"Authorization": f"Bearer {mod1_tok}"}
        mod2_h = {"Authorization": f"Bearer {mod2_tok}"}
        user_h = {"Authorization": f"Bearer {user_tok}"}

        for n in (1, 2, 3):
            res = client.post(
                "/api/moderator/alerts",
                json={
                    "user_id": user_id,
                    "target_type": "comment",
                    "target_id": n,
                    "reason": f"False factual claim #{n}.",
                    "evidence_url": "https://doi.org/10.1038/s41586-020-2649-2",
                },
                headers=mod1_h,
            )
            assert res.status_code == 201
            assert res.json()["alert_number"] == n
            last_alert_id = res.json()["id"]

        # 3rd alert freezes posting immediately.
        assert client.get("/api/auth/me", headers=user_h).json()["posting_frozen"] is True

        # User appeals 3rd alert; same moderator CANNOT decide it.
        assert client.post(f"/api/account/alerts/{last_alert_id}/appeal", json={"reason": "Contesting evidence."}, headers=user_h).status_code == 200
        assert client.post(
            f"/api/moderator/alerts/{last_alert_id}/resolve",
            json={"decision": "final", "response": "Self-confirm attempt."},
            headers=mod1_h,
        ).status_code == 403

        # Different moderator rejects -> permanent suspension + banned fingerprint.
        resolved = client.post(
            f"/api/moderator/alerts/{last_alert_id}/resolve",
            json={"decision": "final", "response": "Verified false claim by second moderator."},
            headers=mod2_h,
        )
        assert resolved.status_code == 200 and resolved.json()["status"] == "final"

        # Session ended and login blocked permanently.
        assert client.get("/api/auth/me", headers=user_h).status_code == 401
        assert client.post("/api/auth/login", json={"email": "violator@example.com", "password": STRONG_PW}).status_code == 403

        with SessionLocal() as db:
            fp = fingerprint_email("violator@example.com")
            assert db.query(BannedEmail).filter(BannedEmail.email_fingerprint == fp).first() is not None

        # Re-registration with banned email is silently refused (no dev token issued).
        rereg = client.post(
            "/api/auth/register",
            json={"email": "violator@example.com", "name": "Back", "password": STRONG_PW, "accepted_rules": True},
        )
        assert rereg.json()["dev_verification_token"] is None
