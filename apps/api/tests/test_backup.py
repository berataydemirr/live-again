"""Kayıt yedeği şifreleme testi (R2 gerektirmez)."""

import pytest
from cryptography.exceptions import InvalidTag

from app.core import backup


def test_records_are_encrypted_and_roundtrip() -> None:
    plain = '{"display_name": "Hüseyin Kaya", "tokens": {"[BABASI]": "Mehmet"}}'.encode()
    blob = backup.encrypt(plain, "gizli-anahtar")
    assert b"Mehmet" not in blob and "Hüseyin".encode() not in blob
    assert backup.decrypt(blob, "gizli-anahtar") == plain
    with pytest.raises(InvalidTag):
        backup.decrypt(blob, "baska-anahtar")


def test_push_is_noop_without_r2() -> None:
    backup.push("memories", "x", "{}")  # R2 ayarlı değil: hata vermeden hiçbir şey yapmaz
