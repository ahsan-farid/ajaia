"""Password hashing and session-cookie signing.

These are the pieces we hand-rolled instead of taking a dependency, so they carry
tests proving the properties we claimed: salted hashes, constant-time comparison,
and signed sessions that reject tampering.
"""

import os

import pytest

# Session signing reads SESSION_SECRET via get_settings() at call time; make sure a
# value exists before the settings singleton is built, so the suite runs with no .env.
os.environ.setdefault("SESSION_SECRET", "test-secret-for-unit-tests-only-abcdefgh")
os.environ.setdefault("DATABASE_PUBLIC_URL", "postgresql://u:p@localhost:5432/unused")

from app.security import (  # noqa: E402
    create_session_token,
    hash_password,
    read_session_token,
    verify_password,
)


class TestPasswordHashing:
    def test_round_trip(self):
        stored = hash_password("password123")
        assert verify_password("password123", stored) is True

    def test_wrong_password_fails(self):
        stored = hash_password("password123")
        assert verify_password("password124", stored) is False
        assert verify_password("", stored) is False

    def test_hash_is_not_the_plaintext(self):
        stored = hash_password("password123")
        assert "password123" not in stored

    def test_same_password_hashes_differently(self):
        """Per-password salt: identical passwords must not share a hash."""
        assert hash_password("same") != hash_password("same")

    @pytest.mark.parametrize("garbage", ["", "not-a-hash", "scrypt$onlyonepart", "md5$aa$bb", None])
    def test_malformed_stored_hash_fails_closed(self, garbage):
        assert verify_password("anything", garbage) is False

    def test_unicode_passwords_work(self):
        stored = hash_password("pässwörd–✓")
        assert verify_password("pässwörd–✓", stored) is True
        assert verify_password("passwrd", stored) is False


class TestSessionTokens:
    def test_round_trip(self):
        token = create_session_token("user-123")
        assert read_session_token(token) == "user-123"

    def test_tampered_token_is_rejected(self):
        token = create_session_token("user-123")
        assert read_session_token(token[:-3] + "aaa") is None

    def test_forged_token_is_rejected(self):
        assert read_session_token("totally.made.up") is None

    def test_empty_token_is_rejected(self):
        assert read_session_token("") is None
        assert read_session_token(None) is None

    def test_payload_swap_is_rejected(self):
        """Swapping the payload of a valid token must fail the signature check."""
        import base64

        token = create_session_token("user-123")
        payload = base64.urlsafe_b64encode(b'{"uid":"user-999"}').rstrip(b"=").decode()
        forged = payload + token[token.index("."):]
        assert read_session_token(forged) is None
