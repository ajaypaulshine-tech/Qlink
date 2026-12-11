# R03 — OCI Vault variables

## Secret names

Every secret is named the same way in OCI Vault and as an environment variable:

```
<APP_CODE>_<VAULT_ENV>_<NAME>          APP_DEV_POSTGRES_PASSWORD
<APP_CODE>_<VAULT_ENV>_<NAME>_<N>      APP_DEV_LLM_API_KEY_1, ..._2   (rotating keys)
```

- **Order: app prefix, then vault environment, then variable name.** Every vault secret, and its env var, follows it: `APP_DEV_POSTGRES_PASSWORD`, never `POSTGRES_PASSWORD` or `POSTGRES_PASSWORD_DEV`.
- **`APP_CODE`** is the short application code, upper case (for example `APP`, `HR`, `FIN`). It is set once in `.env`. Because it comes first, several applications can share one vault without clashing.
- **`VAULT_ENV`** is one of `DEV`, `QA` or `PROD`. A process reads only its own environment's names, so a PROD secret can never be picked up by a DEV process, even in a shared vault.
- **`NAME`** is the upper-cased `Settings` field (`postgres_password` gives `POSTGRES_PASSWORD`).
  - For rotating keys, `NAME` is the base name set in `LLM_API_KEY_SECRET_NAME` / `EMBEDDING_API_KEY_SECRET_NAME`.
  - Rotating keys are numbered from `_1` with no gaps. `LLM_API_KEY_COUNT` says how many to read.
- Use upper case, digits and `_` only. No dots or dashes. The vault's secret name must match exactly.

## Vault connection variables (`.env`, never committed)

| Variable | Meaning |
|---|---|
| `VAULT_ENV` | `DEV` / `QA` / `PROD`. Leave it empty locally: no vault, only plain variables. |
| `OCI_CONFIG_PATH` | Path to the OCI CLI config. If unset, the vault is disabled. |
| `OCI_CONFIG_PROFILE` | Profile in that config (default `DEFAULT`). |
| `OCI_VAULT_ID` | Vault OCID. Its region is used even if the OCI config's region differs. |
| `OCI_COMPARTMENT_ID` | Compartment holding the secrets (falls back to the config's tenancy). |

`oci-config/` (config + `*.pem`) is gitignored. Don't move it, and don't copy the key anywhere committed.

## Adding a secret

1. In OCI Vault, create one secret per environment: `APP_DEV_X`, `APP_QA_X`, `APP_PROD_X`.
2. Add the field to `Settings` with no default value: `x: str | None = None`.
3. Add its field name to `CONFIG.SECRET_FIELDS` in `default.py`.
4. Add `X=` (local fallback) and a commented `# APP_DEV_X=` line to `.env.example`.

Only `src/core/lib/oci_vault.py` imports `oci`. Feature code never talks to the vault (see R04).

**Checked by:** `rules/check_rules.py` (R03: `oci` imported outside `oci_vault.py`).
