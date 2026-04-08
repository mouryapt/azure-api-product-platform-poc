# Azure API Product Platform POC

Demonstrates Senior API Product Engineer expertise:
- **API versioning and backward compatibility checker** — breaking change detection (removed endpoints, new required params, removed response fields), additive change classification, version bump recommendations
- **OAuth2 client credentials validator** — Bearer token validation, scope enforcement, client allowlist, expiry checks; simulates Azure API Management inbound policy logic

## Architecture

```
src/
├── api_version_manager.py  # API spec comparison, breaking change detection, version bump recommendations
└── oauth2_validator.py     # OAuth2 client credentials Bearer token validation
```

## Tech Stack

Python · REST API · OAuth2 · Azure API Management · OpenAPI versioning · pytest

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

## Key Patterns

### API Versioning
- `APISpec` with versioned `APIEndpoint` list (path, method, required params, response fields)
- `APICompatibilityChecker.check()` → `CompatibilityReport` with breaking/additive/warning classifications
- `recommended_version_bump()` → major (breaking), minor (additive), patch (no change)

### OAuth2 Validation
- `ClientCredentials` registry with allowed scopes and active status
- `BearerToken` with expiry, scopes, and signature validity
- `OAuth2ClientCredentialsValidator.validate()` → 5-step check: presence → signature → expiry → client active → scope coverage
- `ValidationResult.to_response_headers()` → standard WWW-Authenticate or X-Client-ID headers
