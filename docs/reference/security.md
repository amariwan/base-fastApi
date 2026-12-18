# Security Reference

Security is split between what the platform implements and what a deployment must configure. This page describes both. The detailed authentication guide is [core_auth's README](../../src/app/core/core_auth/README.md).

## Authentication

Inbound identity is a JWT Bearer token, validated by `app.core.core_auth`:

```mermaid
flowchart TD
    REQ[Authorization: Bearer token] --> HDR{Header present and well-formed?}
    HDR -- no --> E401[401 AUTH_MISSING or AUTH_INVALID_FORMAT]
    HDR -- yes --> ALG[Inspect JOSE header]
    ALG --> NONE{alg = none?}
    NONE -- yes --> E401B[401 always rejected]
    NONE -- no --> MODE{AUTH_MODE}
    MODE -- jwks --> JWKS[Fetch cached JWKS key by kid<br/>HMAC algorithms removed]
    MODE -- hs --> HS[Use AUTH_HS_SECRET]
    JWKS --> CLAIMS[Validate exp, nbf, iss, aud<br/>with clock skew]
    HS --> CLAIMS
    CLAIMS --> BAD{valid?}
    BAD -- no --> E401C[401 mapped error code]
    BAD -- yes --> NORM[Normalize UserClaims<br/>sub required, roles and groups deduplicated]
    NORM --> RBAC{RBAC guard?}
    RBAC -- no --> OK[Request proceeds]
    RBAC -- yes --> CHECK[Expand role hierarchy and compare]
    CHECK --> PASS{allowed?}
    PASS -- no --> E403[403 with required and user roles]
    PASS -- yes --> OK
```

Supported modes:

- **`jwks` (default):** keys are fetched from `AUTH_JWKS_URL`, cached, and rotated by `kid`. An unreachable endpoint produces `503` rather than silently accepting a token.
- **`hs`:** verifies against `AUTH_HS_SECRET`.

Additional safeguards:

- `alg=none` is rejected even when signature validation is disabled.
- In JWKS mode, HMAC algorithms (`HS256/384/512`) are removed from the allowed list to prevent algorithm-confusion attacks.
- Expiry, not-before, issuer, audience, and signature verification are individually configurable (`AUTH_VERIFY_*`), with a bounded clock skew.
- Verification flags are configuration, not a security guarantee. Deployments must enable them.

## Identity model

`UserClaims` normalizes the token into a stable shape: `sub` (required), `roles`, `groups`, plus optional `email`, `name`, `preferred_username`, `organisation`, and `mandant_id`. Roles and groups are lowercased and deduplicated.

Roles are merged from top-level `roles`, top-level `groups`, `realm_access.roles`, and `resource_access.<client>.roles`. An optional prefix (for example `GRPS_Portal_`) is stripped before comparison.

## Authorization: RBAC

| Guard | Requires |
| --- | --- |
| `get_current_user` / `CurrentUser` | Valid identity only |
| `require_read` | One configured read role |
| `require_write` | One configured write role or an admin role |
| `require_delete` | One configured delete role or an admin role |
| `require_admin` | One configured admin role |
| `require_any` | Any configured role |
| `require_roles(resolver)` | Custom role set |

`ROLE_HIERARCHY` expands roles only for the check; `UserClaims.roles` keeps the raw claims for auditability.

**Important:** if a role list is empty, the corresponding guard has no required roles and allows any authenticated user. Configure role lists deliberately. `ROLES_ACTIVE=false` bypasses role checks entirely and should not be used in production.

## Authorization: per-resource ACL

For resource-level ownership, `core_auth.acl` provides Unix-style semantics:

```python
from app.core.core_auth.acl import Perm, ResourceACL, require_acl_perm


@router.delete("/{doc_id}", dependencies=[Depends(require_acl_perm(get_doc_acl, Perm.DELETE))])
async def delete_document(doc_id: int) -> None: ...
```

- Subject: the authenticated user, with groups.
- Resource: owner, group, and owner/group/other permission bits.
- Check order: owner, then group, then other.
- Defaults mirror Unix `644`.

RBAC and ACL are independent and can be combined: a global role requirement plus per-resource ownership.

## Transport and HTTP hardening

| Control | Default | Notes |
| --- | --- | --- |
| Request ID | On | Validates client `X-Request-ID` or generates a UUID; echoed in the response |
| CORS | Configured origins | Defaults to localhost development origins; set explicitly for production |
| Security headers | On | `nosniff`, referrer policy; HSTS and CSP are opt-in |
| Request size limit | 10 MB / 50 MB uploads | `413` before the handler |
| Rate limiting | Off | In-process fixed window per client host; not a distributed edge control |
| Unified errors | On | Stable envelope; no stack traces in handled responses |
| HTTP fault logging | On | Request ID included; avoid logging sensitive payloads |

## Secrets

- Configuration comes from environment variables or env files. Do not commit `.env`.
- `/runtime-config` redacts `AUTH_HS_SECRET`, `DB_PASSWORD`, `HS_SECRET`, and S3 credentials, and requires the admin role.
- Core AI telemetry excludes prompts, responses, credentials, tool arguments, and retrieved documents.
- Logs should contain identifiers, not tokens or payloads.

## Multi-tenancy

The platform exposes tenant-related claims (`organisation`, `mandant_id`) but does not enforce tenant isolation for your data. Services must:

- Derive tenant identity from trusted authentication context, never from client input or model output.
- Scope every persistence, cache, and retrieval operation to that tenant.
- Add negative tests proving cross-tenant access fails.

Core cache keys are namespaced by `CACHE_KEY_PREFIX`; include tenant identity in your own keys.

## AI security boundary

See [AI](ai.md). In short: AI is off by default, cloud data transfer is opt-in, endpoints are allowlisted, tools require explicit permissions and approval, and inputs/outputs are bounded. Model output is untrusted input.

## Deployment responsibilities

The platform does not provide:

- TLS termination or certificate management;
- HSTS/CSP policy decisions (headers exist, policy does not);
- identity-provider configuration and key protection;
- WAF, DDoS protection, or global rate limiting;
- secret storage and rotation;
- database/object-storage network isolation and backups;
- audit trails, retention, or privacy compliance;
- penetration testing or certification.

## Security checklist

- [ ] `AUTH_VALIDATE_SIGNATURE=true` and claim verification enabled.
- [ ] JWKS URL, issuer, and audience pinned to the real IdP.
- [ ] Role lists configured; `ROLES_ACTIVE=true`.
- [ ] ACLs used for resource-level access; tenant scoping enforced.
- [ ] CORS restricted to real origins.
- [ ] HSTS/CSP enabled behind TLS where appropriate.
- [ ] Rate limiting at the edge.
- [ ] Secrets managed outside the repository.
- [ ] Negative tests for unauthorized and cross-tenant access.
