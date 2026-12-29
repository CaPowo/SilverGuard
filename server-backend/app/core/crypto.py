"""
Symmetric Authenticated Encryption (Fernet AES-128-CBC + HMAC-SHA256) for LLM Provider API Keys.
Key is derived deterministically from APP_MASTER_KEY in `.env`.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    master = get_settings().app_master_key.encode("utf-8")
    digest = hashlib.sha256(master).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str) -> str:
    clean = (plaintext or "").strip()
    if not clean:
        return ""
    return _get_fernet().encrypt(clean.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    clean = (ciphertext or "").strip()
    if not clean:
        return ""
    try:
        return _get_fernet().decrypt(clean.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_api_key(plaintext: str) -> str:
    clean = (plaintext or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "*" * len(clean)
    return f"{clean[:4]}****{clean[-4:]}"
