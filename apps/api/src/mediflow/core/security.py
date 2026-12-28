"""Password hashing, token hashing, and authenticated encryption.

Raw tokens and recovery codes are never persisted; only digests are stored.
Sensitive payloads (MFA secrets, outbox messages) are encrypted with AES-256-GCM
using the 32-byte key validated by Settings.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re
import secrets
from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from argon2.low_level import Type
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from mediflow.core.config import ENCRYPTION_KEY_HEX_LENGTH

_PASSWORD_HASHER: Final = PasswordHasher(type=Type.ID)
_NONCE_BYTES: Final = 12
_RECOVERY_HMAC_DOMAIN: Final = b"mediflow-recovery-code-v1"
_HEX_KEY: Final = re.compile(r"^[0-9a-fA-F]{64}$")


class DecryptionError(Exception):
    """Raised when an encrypted value fails authentication or is malformed."""


def key_from_hex(key_hex: str) -> bytes:
    """Convert the 64-character hex key from Settings into 32 raw bytes."""

    if len(key_hex) != ENCRYPTION_KEY_HEX_LENGTH or not _HEX_KEY.fullmatch(key_hex):
        raise ValueError("APP_ENCRYPTION_KEY must be 64 hex characters")
    return bytes.fromhex(key_hex)


def hash_password(password: str) -> str:
    """Return an Argon2id PHC hash string."""

    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash without leaking why it failed."""

    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except VerificationError, ValueError:
        return False


def new_random_token() -> str:
    """Generate a 256-bit URL-safe raw token for invite, reset or session use."""

    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return the SHA-256 digest stored in place of a raw token."""

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_recovery_code() -> str:
    """Generate a single-use recovery code (64 bits of entropy)."""

    return secrets.token_hex(8).upper()


class Crypto:
    """Authenticated encryption and keyed recovery-code hashing."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("AES-256-GCM requires a 32-byte key")
        self._key = key
        self._aesgcm = AESGCM(key)
        self._recovery_key = hmac.new(key, _RECOVERY_HMAC_DOMAIN, hashlib.sha256).digest()

    @classmethod
    def from_hex(cls, key_hex: str) -> Crypto:
        return cls(key_from_hex(key_hex))

    def encrypt(self, plaintext: str, *, associated_data: str | None = None) -> str:
        """Encrypt UTF-8 text as base64(nonce || ciphertext || tag)."""

        nonce = os.urandom(_NONCE_BYTES)
        aad = associated_data.encode("utf-8") if associated_data is not None else None
        sealed = self._aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)
        return base64.urlsafe_b64encode(nonce + sealed).decode("ascii")

    def decrypt(self, payload: str, *, associated_data: str | None = None) -> str:
        """Decrypt and authenticate a value produced by encrypt()."""

        try:
            raw = base64.urlsafe_b64decode(payload.encode("ascii"))
            if len(raw) <= _NONCE_BYTES:
                raise DecryptionError("Encrypted payload is too short")
            aad = associated_data.encode("utf-8") if associated_data is not None else None
            plaintext = self._aesgcm.decrypt(raw[:_NONCE_BYTES], raw[_NONCE_BYTES:], aad)
            return plaintext.decode("utf-8")
        except (InvalidTag, ValueError, UnicodeDecodeError, binascii.Error) as exc:
            raise DecryptionError("Encrypted payload could not be authenticated") from exc

    def hash_recovery_code(self, code: str) -> str:
        """Return the HMAC-SHA256 digest stored for a recovery code."""

        normalized = code.strip().upper()
        return hmac.new(self._recovery_key, normalized.encode("utf-8"), hashlib.sha256).hexdigest()
