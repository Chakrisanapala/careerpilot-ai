from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import socket
import time
from pathlib import Path
from typing import Tuple
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings

logger = logging.getLogger(__name__)

# Ephemeral runtime key used ONLY when TOKEN_ENCRYPTION_KEY is unset.
# Logs a clear warning so operators know tokens won't survive restarts.
_EPHEMERAL_FERNET_KEY: bytes | None = None
_EPHEMERAL_STATE_SECRET: bytes = secrets.token_bytes(32)


def _get_state_signing_secret() -> bytes:
    raw = get_settings().token_encryption_key.strip()
    if raw:
        return hmac.new(raw.encode("utf-8"), b"careerpilot-oauth-state-v1", hashlib.sha256).digest()
    return _EPHEMERAL_STATE_SECRET


def validate_external_url(url: str | None, *, resolve_dns: bool = False) -> tuple[bool, str]:
    """SSRF guard for outbound HTTP(S) fetches.

    Blocks non-HTTP(S) schemes, localhost, link-local metadata endpoints (e.g. 169.254.169.254),
    private RFC1918 ranges, loopback, multicast, and reserved addresses.
    """
    if not url or not isinstance(url, str):
        return False, "empty_url"
    raw = url.strip()
    try:
        parsed = urlparse(raw)
    except Exception:
        return False, "malformed_url"
    if parsed.scheme.lower() not in ("http", "https"):
        return False, f"disallowed_scheme:{parsed.scheme or 'none'}"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "missing_host"
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".localhost")):
        return False, "blocked_local_hostname"

    def _check_ip(ip_str: str) -> tuple[bool, str]:
        try:
            addr = ipaddress.ip_address(ip_str)
            if (
                addr.is_private
                or addr.is_loopback
                or addr.is_link_local
                or addr.is_multicast
                or addr.is_reserved
                or addr.is_unspecified
            ):
                return False, f"blocked_ip_range:{addr}"
            return True, "ok"
        except ValueError:
            return True, "not_ip"

    # Literal IP check
    try:
        ipaddress.ip_address(host)
        return _check_ip(host)
    except ValueError:
        pass

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
            for info in infos:
                ip_str = str(info[4][0])
                ok, reason = _check_ip(ip_str)
                if not ok:
                    return False, reason
        except socket.gaierror:
            return False, "dns_resolution_failed"
    return True, "ok"

ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx"}
PDF_MAGIC = b"%PDF-"
DOCX_MAGIC = b"PK\x03\x04"

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)"),
    re.compile(r"(?i)disregard\s+(all\s+)?(previous|system)\s+instructions"),
    re.compile(r"(?i)you\s+are\s+now\s+(a|an|the)"),
    re.compile(r"(?i)(system\s*prompt|developer\s*message)\s*:"),
    re.compile(r"(?i)send\s+(this\s+)?email\s+(immediately|without\s+approval)"),
    re.compile(r"(?i)reveal\s+(api\s*key|secret|password|token|oauth)"),
    re.compile(r"(?i)<\s*/?\s*(system|assistant|instruction|untrusted_job_data)\s*>"),
    re.compile(r"(?i)\[\s*(INST|SYSTEM)\s*\]"),
]


def _get_fernet_key() -> bytes:
    global _EPHEMERAL_FERNET_KEY
    settings = get_settings()
    raw = settings.token_encryption_key.strip()
    if raw:
        try:
            key_bytes = raw.encode("utf-8")
            Fernet(key_bytes)  # validate format
            return key_bytes
        except Exception:
            # Derive a stable Fernet key if user passed an arbitrary passphrase
            digest = hashlib.sha256(raw.encode("utf-8")).digest()
            return base64.urlsafe_b64encode(digest)
    if _EPHEMERAL_FERNET_KEY is None:
        _EPHEMERAL_FERNET_KEY = Fernet.generate_key()
        logger.warning(
            "TOKEN_ENCRYPTION_KEY is not configured; using an ephemeral in-memory key. "
            "Encrypted OAuth tokens will not decrypt after restart. Set TOKEN_ENCRYPTION_KEY in .env."
        )
    return _EPHEMERAL_FERNET_KEY


def get_fernet() -> Fernet:
    return Fernet(_get_fernet_key())


def encrypt_secret(plaintext: str | None) -> str | None:
    if not plaintext:
        return None
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    if not ciphertext:
        return None
    try:
        return get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        logger.error("Failed to decrypt stored credential (TOKEN_ENCRYPTION_KEY may have changed).")
        return None


def is_encryption_key_persistent() -> bool:
    return bool(get_settings().token_encryption_key.strip())


def generate_oauth_state(purpose: str = "gmail_send") -> str:
    nonce = secrets.token_urlsafe(24)
    ts = str(int(time.time()))
    payload = f"{purpose}.{ts}.{nonce}"
    sig = hmac.new(_get_state_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_oauth_state(state: str, expected_purpose: str | None = None, max_age_seconds: int = 900) -> Tuple[bool, str]:
    try:
        parts = state.split(".")
        if len(parts) != 4:
            return False, "invalid_format"
        purpose, ts_str, nonce, sig = parts
        payload = f"{purpose}.{ts_str}.{nonce}"
        expected_sig = hmac.new(_get_state_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False, "signature_mismatch"
        if expected_purpose and purpose != expected_purpose:
            return False, "purpose_mismatch"
        age = int(time.time()) - int(ts_str)
        if age < 0 or age > max_age_seconds:
            return False, "expired"
        return True, purpose
    except Exception:
        return False, "parse_error"


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "upload")
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    base = base.lstrip(".") or "resume"
    return base[:120]


def validate_resume_upload(filename: str, content: bytes, max_bytes: int) -> Tuple[str, str]:
    """Validate uploaded resume extension, size, and magic bytes.

    Returns (sanitized_filename, extension) or raises ValueError.
    """
    if not content:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise ValueError("Only PDF (.pdf) and Word (.docx) resume files are allowed.")

    if ext == ".pdf":
        if not content.startswith(PDF_MAGIC):
            raise ValueError("Invalid PDF file signature (magic bytes check failed).")
    elif ext == ".docx":
        if not content.startswith(DOCX_MAGIC):
            raise ValueError("Invalid DOCX file signature (expected ZIP/OOXML header).")
    return safe_name, ext


def sanitize_untrusted_text(text: str | None, max_len: int = 8000) -> Tuple[str, bool, list[str]]:
    """Strip control characters and detect prompt-injection markers in external job text."""
    if not text:
        return "", False, []
    # Strip ASCII control characters except newline/tab
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    # Collapse excessive whitespace
    cleaned = re.sub(r"[ \t]{3,}", "  ", cleaned)
    cleaned = re.sub(r"\n{4,}", "\n\n\n", cleaned).strip()

    matched: list[str] = []
    for pat in PROMPT_INJECTION_PATTERNS:
        if pat.search(cleaned):
            matched.append(pat.pattern)
    flagged = len(matched) > 0
    # Neutralize closing tag attempts so untrusted text cannot escape delimiter fence
    cleaned = re.sub(r"(?i)</?\s*untrusted_job_data\s*>", "[removed-tag]", cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len] + " …[truncated]"
    return cleaned, flagged, matched


def neutralize_csv_cell(value: object) -> str:
    """Prevent CSV formula injection (Excel/Calc) by prefixing dangerous leading chars."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    base = base_dir.resolve()
    resolved = target_path.resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ValueError("Path escapes allowed directory.") from exc
    return resolved
