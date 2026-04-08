"""
Tests for OAuth2ClientCredentialsValidator.
"""
import pytest
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.oauth2_validator import (
    BearerToken,
    ClientCredentials,
    OAuth2ClientCredentialsValidator,
    TokenStatus,
)


# ------------------------------------------------------------------ #
# Fixtures                                                             #
# ------------------------------------------------------------------ #

def make_validator_with_client(client_id="client-001", scopes=None):
    validator = OAuth2ClientCredentialsValidator()
    credentials = ClientCredentials(
        client_id=client_id,
        allowed_scopes=scopes or {"api:read", "api:write"},
    )
    validator.register_client(credentials)
    return validator


def issue_valid_token(validator, client_id="client-001", scopes=None, token_value="tok-valid-001"):
    token = BearerToken(
        token=token_value,
        client_id=client_id,
        scopes=scopes or {"api:read", "api:write"},
        issued_at=time.time(),
        expires_at=time.time() + 3600,
        is_signature_valid=True,
    )
    validator.issue_token(token)
    return token_value


def issue_expired_token(validator, client_id="client-001", token_value="tok-expired-001"):
    token = BearerToken(
        token=token_value,
        client_id=client_id,
        scopes={"api:read"},
        issued_at=time.time() - 7200,
        expires_at=time.time() - 3600,
    )
    validator.issue_token(token)
    return token_value


# ------------------------------------------------------------------ #
# TestMissingToken                                                     #
# ------------------------------------------------------------------ #

class TestMissingToken:

    def test_none_token_returns_missing(self):
        validator = make_validator_with_client()
        result = validator.validate(None, {"api:read"})
        assert result.status == TokenStatus.MISSING
        assert not result.is_authorised

    def test_empty_string_returns_missing(self):
        validator = make_validator_with_client()
        result = validator.validate("", {"api:read"})
        assert result.status == TokenStatus.MISSING


# ------------------------------------------------------------------ #
# TestInvalidToken                                                     #
# ------------------------------------------------------------------ #

class TestInvalidToken:

    def test_unknown_token_returns_invalid_signature(self):
        validator = make_validator_with_client()
        result = validator.validate("Bearer unknown-token", {"api:read"})
        assert result.status == TokenStatus.INVALID_SIGNATURE

    def test_invalid_signature_token_rejected(self):
        validator = make_validator_with_client()
        token = BearerToken(
            token="bad-sig-token",
            client_id="client-001",
            scopes={"api:read"},
            issued_at=time.time(),
            expires_at=time.time() + 3600,
            is_signature_valid=False,
        )
        validator.issue_token(token)
        result = validator.validate("bad-sig-token", {"api:read"})
        assert result.status == TokenStatus.INVALID_SIGNATURE


# ------------------------------------------------------------------ #
# TestExpiredToken                                                     #
# ------------------------------------------------------------------ #

class TestExpiredToken:

    def test_expired_token_returns_expired(self):
        validator = make_validator_with_client()
        token_val = issue_expired_token(validator)
        result = validator.validate(token_val, {"api:read"})
        assert result.status == TokenStatus.EXPIRED
        assert not result.is_authorised


# ------------------------------------------------------------------ #
# TestInactiveClient                                                   #
# ------------------------------------------------------------------ #

class TestInactiveClient:

    def test_revoked_client_returns_not_authorised(self):
        validator = make_validator_with_client()
        token_val = issue_valid_token(validator)
        validator.revoke_client("client-001")
        result = validator.validate(token_val, {"api:read"})
        assert result.status == TokenStatus.CLIENT_NOT_AUTHORISED

    def test_unregistered_client_returns_not_authorised(self):
        validator = OAuth2ClientCredentialsValidator()
        token = BearerToken(
            token="tok-unregistered",
            client_id="unknown-client",
            scopes={"api:read"},
            issued_at=time.time(),
            expires_at=time.time() + 3600,
        )
        validator.issue_token(token)
        result = validator.validate("tok-unregistered", {"api:read"})
        assert result.status == TokenStatus.CLIENT_NOT_AUTHORISED


# ------------------------------------------------------------------ #
# TestScopeEnforcement                                                 #
# ------------------------------------------------------------------ #

class TestScopeEnforcement:

    def test_insufficient_scope_rejected(self):
        validator = make_validator_with_client()
        issue_valid_token(validator, scopes={"api:read"})
        result = validator.validate("tok-valid-001", {"api:write"})
        assert result.status == TokenStatus.INSUFFICIENT_SCOPE

    def test_exact_scope_match_passes(self):
        validator = make_validator_with_client()
        issue_valid_token(validator, scopes={"api:read"})
        result = validator.validate("tok-valid-001", {"api:read"})
        assert result.status == TokenStatus.VALID

    def test_superset_scopes_pass_required(self):
        validator = make_validator_with_client()
        issue_valid_token(validator, scopes={"api:read", "api:write", "api:admin"})
        result = validator.validate("tok-valid-001", {"api:read"})
        assert result.is_authorised is True

    def test_empty_required_scopes_passes(self):
        validator = make_validator_with_client()
        issue_valid_token(validator)
        result = validator.validate("tok-valid-001", set())
        assert result.is_authorised is True


# ------------------------------------------------------------------ #
# TestValidToken                                                       #
# ------------------------------------------------------------------ #

class TestValidToken:

    def test_valid_token_returns_valid_status(self):
        validator = make_validator_with_client()
        issue_valid_token(validator)
        result = validator.validate("tok-valid-001", {"api:read"})
        assert result.status == TokenStatus.VALID
        assert result.is_authorised is True

    def test_bearer_prefix_stripped(self):
        validator = make_validator_with_client()
        issue_valid_token(validator)
        result = validator.validate("Bearer tok-valid-001", {"api:read"})
        assert result.is_authorised is True

    def test_client_id_in_result(self):
        validator = make_validator_with_client()
        issue_valid_token(validator)
        result = validator.validate("tok-valid-001", {"api:read"})
        assert result.client_id == "client-001"

    def test_granted_scopes_in_result(self):
        validator = make_validator_with_client()
        issue_valid_token(validator, scopes={"api:read", "api:write"})
        result = validator.validate("tok-valid-001", {"api:read"})
        assert "api:read" in result.granted_scopes

    def test_response_headers_for_authorised(self):
        validator = make_validator_with_client()
        issue_valid_token(validator)
        result = validator.validate("tok-valid-001", {"api:read"})
        headers = result.to_response_headers()
        assert "X-Client-ID" in headers

    def test_response_headers_for_unauthorised(self):
        validator = make_validator_with_client()
        result = validator.validate(None, {"api:read"})
        headers = result.to_response_headers()
        assert "WWW-Authenticate" in headers
