# R09 — Authentication and tenancy

Every route needs a signed-in user, except sign-in, `/health` and the device gateway.
Who the caller is, and which company or sub company they may see, comes **only from the
token's user row**, never from the request.

## Rules

- **Every route** has `CurrentUser`, `Depends(get_caller)`, `require_roles(...)` or (Accounts) `AccountsBooks` / `feature_books(...)` in its signature or
  `dependencies=[...]`. Exempt: `/health`, `POST /auth/login`, and `/device-gateway/*` (serial number + secret header).
- **Tokens** are HS256 JWTs with only `sub` and `jti`. Role, tenant and active status are read from the user row on
  every request. Logout revokes the `jti` in Redis until it would have expired.
- **Tenant scope:** `tenancy.scope_conds(caller, ...)` goes into every query; query parameters may only narrow it.
  An id outside the scope is `404`, never `403`.
- **Read-only viewer** (`SUPER_ADMIN_VIEWER`): `403 READ_ONLY_ACCOUNT` on every non-GET, enforced in `get_caller`.
- **Module gate:** `modules.assert_feature` answers `403 FEATURE_DISABLED` when the subscription lacks the feature.
- **Hashing:** only `core/lib/security.py` imports `jwt` or `argon2`. Passwords are argon2id. Device secrets are
  random, stored as SHA-256, shown once.
- **Every write** records one activity-log entry (`activity.record(caller, ..., tx=tx)`) in its own transaction.

**Checked by:** `rules/check_rules.py` (R09: `jwt` / `argon2` imports; a route without a caller dependency).
