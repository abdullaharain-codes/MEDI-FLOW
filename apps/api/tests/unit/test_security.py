from __future__ import annotations

import re
from typing import Any

import pytest
from pydantic import ValidationError

from mediflow.core.config import Settings
from mediflow.core.security import (
    Crypto,
    DecryptionError,
    hash_password,
    hash_token,
    key_from_hex,
    new_random_token,
    new_recovery_code,
    verify_password,
)
from mediflow.core.ulid import encode_ulid, new_ulid

pytestmark = pytest.mark.unit

_KEY = "a" * 64


def test_settings_validates_encryption_key_length_and_hex() -> None:
    base: dict[str, Any] = {
        "database_url": "mysql+pymysql://u:p@127.0.0.1:3307/mediflow",
        "migrator_database_url": "mysql+pymysql://m:p@127.0.0.1:3307/mediflow",
        "redis_url": "redis://:p@127.0.0.1:6380/0",
    }
    settings = Settings(app_encryption_key=_KEY, **base)
    assert len(bytes.fromhex(settings.app_encryption_key)) == 32
    assert settings.app_origin == "http://localhost:3000"

    with pytest.raises(ValidationError):
        Settings(app_encryption_key="change-me-encryption-key", **base)
    with pytest.raises(ValidationError):
        Settings(app_encryption_key="g" * 64, **base)

    with pytest.raises(ValueError, match="64 hex characters"):
        key_from_hex("short")


def test_password_hash_is_argon2id_and_verifies() -> None:
    digest = hash_password("correct horse battery staple")
    assert digest.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", digest) is True
    assert verify_password("wrong password", digest) is False
    assert verify_password("correct horse battery staple", "not-a-hash") is False


def test_random_token_digest_is_sha256_and_raw_token_is_unique() -> None:
    token = new_random_token()
    assert len(token) >= 40
    assert hash_token(token) == hash_token(token)
    assert re.fullmatch(r"[0-9a-f]{64}", hash_token(token))
    assert token != new_random_token()


def test_aes_gcm_encrypt_decrypt_round_trip() -> None:
    crypto = Crypto.from_hex(_KEY)
    plaintext = '{"to":"test@example.com","body":"token=abc"}'
    sealed = crypto.encrypt(plaintext, associated_data="outbox:1")
    assert "test@example.com" not in sealed
    assert "abc" not in sealed
    assert crypto.decrypt(sealed, associated_data="outbox:1") == plaintext

    with pytest.raises(DecryptionError):
        crypto.decrypt(sealed, associated_data="outbox:2")
    with pytest.raises(DecryptionError):
        crypto.decrypt(sealed[:-2] + ("AA" if not sealed.endswith("AA") else "BB"))


def test_recovery_code_hmac_uses_domain_separation_and_normalizes() -> None:
    crypto = Crypto.from_hex(_KEY)
    code = new_recovery_code()
    digest = crypto.hash_recovery_code(code)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest == crypto.hash_recovery_code(f"  {code.lower()}  ")
    assert digest != crypto.hash_recovery_code(new_recovery_code())
    assert digest != hash_token(code)


def test_ulid_is_26_chars_and_time_sortable() -> None:
    first = encode_ulid(1_000_000, b"\x00" * 10)
    second = encode_ulid(1_000_001, b"\x00" * 10)
    assert len(first) == 26
    assert first < second
    assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", new_ulid())
