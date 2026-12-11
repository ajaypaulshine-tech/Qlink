# R04 — Secrets from the vault

Secrets are resolved **once, at startup, inside `Settings`**. Feature code only ever does:

```python
from src.core.config import get_settings

password = get_settings().postgres_password
```

## Resolution order (already implemented — don't re-implement)

1. OCI Vault secret `<APP_CODE>_<VAULT_ENV>_<NAME>`.
2. An environment variable with that same name.
3. The plain variable (`POSTGRES_PASSWORD`), used for local development with `VAULT_ENV` empty.

Rotating API keys (`..._1`, `..._2`) are resolved by `core/lib/secrets.resolve_numbered_secrets`. The cognitive lib already does this; feature code never needs to.

## Rules

- **Never read the environment directly.**
  - Don't use `os.environ`, `os.getenv` or `dotenv` in feature code.
  - Only `core/config`, `core/lib/secrets.py` and `main.py` may.
  - A new setting is a new `Settings` field, with its default in `CONFIG`.
- **Never log, print, return or raise a secret value.** Not in exceptions, metering labels, API responses or tests.
  - You may log the secret's **name** and where it came from. The startup log does that: `[startup] vault secrets read: APP_DEV_LLM_API_KEY_1, APP_DEV_LLM_API_KEY_2`.
- **Never put a secret in code, `default.py`, `.env.example`, tests, docs or a commit.** `.env.example` holds empty values and commented names only.
- **Never call `get_vault_service()` from feature code.** If a value must come from the vault, make it a `Settings` field (R03, "Adding a secret").
- When an AI assistant is shown a secret value, it must not repeat it, write it to a committed file or send it to any external service.

**Checked by:** `rules/check_rules.py` (R04: `os.environ` / `os.getenv` / `dotenv` outside the allowed files).
