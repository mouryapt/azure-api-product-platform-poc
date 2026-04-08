"""
OAuth2 client credentials validator.
Models the token validation logic applied at Azure API Management gateway —
validates Bearer tokens, enforces scopes, and checks client allowlists.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set


class TokenStatus(Enum):
    VALID = "valid"
    EXPIRED = "expired"
    INVALID_SIGNATURE = "invalid_signature"
    INSUFFICIENT_SCOPE = "insufficient_scope"
    CLIENT_NOT_AUTHORISED = "client_not_authorised"
    MISSING = "missing"


@dataclass
class ClientCredentials:
    client_id: str
    allowed_scopes: Set[str]
    is_active: bool = True
    environment: str = "production"


@dataclass
class BearerToken:
    token: str
    client_id: str
    scopes: Set[str]
    issued_at: float
    expires_at: float
    is_signature_valid: bool = True

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def is_valid(self) -> bool:
        return self.is_signature_valid and not self.is_expired


@dataclass
class ValidationResult:
    status: TokenStatus
    client_id: Optional[str] = None
    granted_scopes: Set[str] = field(default_factory=set)
    error_description: Optional[str] = None

    @property
    def is_authorised(self) -> bool:
        return self.status == TokenStatus.VALID

    def to_response_headers(self) -> Dict[str, str]:
        if self.is_authorised:
            return {"X-Client-ID": self.client_id or "", "X-Scopes": " ".join(sorted(self.granted_scopes))}
        return {"WWW-Authenticate": f'Bearer error="{self.status.value}"'}


class OAuth2ClientCredentialsValidator:
    """
    Validates OAuth2 client credentials Bearer tokens at the API gateway layer.
    Simulates Azure API Management inbound policy validation:
    - Bearer token presence check
    - Signature validation
    - Expiry check
    - Scope enforcement
    - Client allowlist check
    """

    def __init__(self) -> None:
        self._clients: Dict[str, ClientCredentials] = {}
        self._token_store: Dict[str, BearerToken] = {}  # token → BearerToken

    def register_client(self, credentials: ClientCredentials) -> None:
        self._clients[credentials.client_id] = credentials

    def issue_token(self, token: BearerToken) -> None:
        """Register a token in the store (simulates token introspection endpoint)."""
        self._token_store[token.token] = token

    def validate(self, bearer_token: Optional[str], required_scopes: Set[str]) -> ValidationResult:
        """
        Validate a Bearer token for the requested operation.

        Checks (in order):
        1. Token presence
        2. Token exists in store (signature check)
        3. Token not expired
        4. Client is registered and active
        5. Token scopes cover required_scopes
        """
        if not bearer_token:
            return ValidationResult(
                status=TokenStatus.MISSING,
                error_description="Authorization header missing",
            )

        # Strip "Bearer " prefix if present
        raw_token = bearer_token.replace("Bearer ", "").strip()

        token_obj = self._token_store.get(raw_token)
        if token_obj is None or not token_obj.is_signature_valid:
            return ValidationResult(
                status=TokenStatus.INVALID_SIGNATURE,
                error_description="Token not recognised or signature invalid",
            )

        if token_obj.is_expired:
            return ValidationResult(
                status=TokenStatus.EXPIRED,
                client_id=token_obj.client_id,
                error_description="Token has expired",
            )

        client = self._clients.get(token_obj.client_id)
        if client is None or not client.is_active:
            return ValidationResult(
                status=TokenStatus.CLIENT_NOT_AUTHORISED,
                client_id=token_obj.client_id,
                error_description="Client not registered or inactive",
            )

        missing_scopes = required_scopes - token_obj.scopes
        if missing_scopes:
            return ValidationResult(
                status=TokenStatus.INSUFFICIENT_SCOPE,
                client_id=token_obj.client_id,
                error_description=f"Missing required scopes: {missing_scopes}",
            )

        return ValidationResult(
            status=TokenStatus.VALID,
            client_id=token_obj.client_id,
            granted_scopes=token_obj.scopes,
        )

    def revoke_client(self, client_id: str) -> bool:
        client = self._clients.get(client_id)
        if client:
            client.is_active = False
            return True
        return False

    def get_client(self, client_id: str) -> Optional[ClientCredentials]:
        return self._clients.get(client_id)
