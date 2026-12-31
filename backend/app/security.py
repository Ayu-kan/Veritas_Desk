from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from collections import defaultdict, deque
from typing import Any

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.config import settings

_ph = PasswordHasher()  # Argon2id by default in argon2-cffi

DISPOSABLE_EMAIL_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com", "temp-mail.org",
    "throwaway.email", "yopmail.com", "sharklasers.com", "trashmail.com", "fakeinbox.com",
    "getnada.com", "maildrop.cc", "dispostable.com", "mohmal.com",
}

COMMON_PASSWORDS = {
    "password1234", "password12345", "123456789012", "1234567890123", "qwertyuiop12",
    "letmein12345", "welcome12345", "iloveyou1234", "admin1234567", "changeme1234",
    "password!234", "abc123456789", "monkey123456", "dragon123456", "football1234",
    "baseball1234", "princess1234", "sunshine1234", "superman1234", "trustno11234",
}


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """Return (is_valid, needs_rehash). Supports Argon2id and legacy scrypt hashes."""
    if stored_hash.startswith("$argon2"):
        try:
            _ph.verify(stored_hash, password)
            return True, _ph.check_needs_rehash(stored_hash)
        except (VerifyMismatchError, InvalidHashError):
            return False, False
    # Legacy scrypt compatibility (auto-rehashed to Argon2id on login).
    try:
        scheme, salt, hex_digest = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False, False
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
        ok = hmac.compare_digest(candidate.hex(), hex_digest)
        return ok, ok
    except ValueError:
        return False, False


def validate_password_policy(password: str) -> str | None:
    if len(password) < 12:
        return "Password must be at least 12 characters long."
    if len(password) > 128:
        return "Password must be at most 128 characters long."
    if password.strip().lower() in COMMON_PASSWORDS or len(set(password.strip())) < 4:
        return "This password is too common or predictable. Choose a longer passphrase."
    return None


def is_disposable_email(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].strip().lower()
    return domain in DISPOSABLE_EMAIL_DOMAINS


def fingerprint_email(email: str) -> str:
    """Protected HMAC-SHA256 fingerprint used solely to enforce permanent email bans."""
    norm = email.strip().lower()
    return hmac.new(settings.secret_key.encode("utf-8"), norm.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def generate_email_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_code(secret: str, counter: int) -> str:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp_code(secret: str, code: str, last_used_counter: int | None = None) -> int | None:
    """Verify RFC 6238 TOTP (+/- 1 30s window) with single-use counter tracking."""
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return None
    now_counter = int(time.time()) // 30
    for delta in (-1, 0, 1):
        ctr = now_counter + delta
        if last_used_counter is not None and ctr <= last_used_counter:
            continue
        if hmac.compare_digest(_totp_code(secret, ctr), cleaned):
            return ctr
    return None


def make_totp_uri(secret: str, email: str, issuer: str = "Veritas Papers") -> str:
    from urllib.parse import quote
    return f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def generate_recovery_codes(count: int = 10) -> list[str]:
    return [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}".upper() for _ in range(count)]


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def create_access_token(user_id: int, role: str, session_id: int | None = None) -> str:
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "sid": session_id,
        "exp": int(time.time()) + settings.token_ttl_seconds,
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.secret_key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected = hmac.new(settings.secret_key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64encode(expected), sig_b64):
            return None
        payload = json.loads(_b64decode(encoded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


async def verify_turnstile(token: str | None, remote_ip: str | None = None) -> bool:
    """Verify Cloudflare Turnstile token when TURNSTILE_SECRET_KEY is configured."""
    if not settings.turnstile_secret_key:
        # Dev mode without secret key: allow requests so local testing works.
        return True
    if not token:
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={"secret": settings.turnstile_secret_key, "response": token, "remoteip": remote_ip or ""},
            )
            return bool(resp.json().get("success"))
    except Exception:
        return False


# shortcut: in-memory per-process sliding window; swap to Redis for multi-worker production.
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, limit: int | None = None, window_seconds: int = 60) -> bool:
    max_calls = limit or settings.rate_limit_per_minute
    now = time.monotonic()
    bucket = _rate_buckets[key]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()
    if len(bucket) >= max_calls:
        return False
    bucket.append(now)
    return True
