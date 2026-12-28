"""ULID generation using Crockford Base32, without an extra dependency."""

from __future__ import annotations

import os
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_MAX_TIMESTAMP_MS = (1 << 48) - 1


def encode_ulid(timestamp_ms: int, entropy: bytes) -> str:
    """Encode a 48-bit millisecond timestamp and 80 bits of entropy as 26 chars."""

    if not 0 <= timestamp_ms <= _MAX_TIMESTAMP_MS:
        raise ValueError("ULID timestamp must be a 48-bit unsigned millisecond value")
    if len(entropy) != 10:
        raise ValueError("ULID entropy must be exactly 10 bytes")
    value = (timestamp_ms << 80) | int.from_bytes(entropy, "big")
    return "".join(_ALPHABET[(value >> shift) & 0x1F] for shift in range(125, -1, -5))


def new_ulid() -> str:
    """Return a lexicographically sortable, 26-character public identifier."""

    timestamp_ms = time.time_ns() // 1_000_000
    return encode_ulid(timestamp_ms, os.urandom(10))
