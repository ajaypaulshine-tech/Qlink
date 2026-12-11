# Coding rules

These are the rules for every backend built from this template. They apply to every
developer, and to every AI assistant: Claude Code reads them through `CLAUDE.md`,
Codex and other agents through `AGENTS.md`. Code that breaks a rule does not get merged.

| # | Rule | One line |
|---|---|---|
| R01 | [Project structure](01-project-structure.md) | Every file has one place; a feature is routes → service → repository. |
| R02 | [Constants in `default.py`](02-constants-default.md) | No hard-coded strings or numbers in code. |
| R03 | [OCI Vault variables](03-oci-vault-variables.md) | Secret names are `<APP_CODE>_<VAULT_ENV>_<NAME>`. |
| R04 | [Secrets from the vault](04-secrets-from-vault.md) | Secrets are read only through `Settings` / `core/lib/secrets`; never logged. |
| R05 | [try / except / metering](05-try-except-metering.md) | One `try/except/finally` per function, with a `Meter`. |
| R06 | [Logging](06-logging.md) | loguru only, texts from `default.py`, no secrets or personal data. |
| R07 | [Pattern matching needs an impact analysis](07-pattern-matching-impact.md) | Regex / fuzzy / keyword matching is allowed once analysed and tagged technical or restricted; free-text business decisions are forbidden. |
| R08 | [Cognitive services from the lib](08-cognitive-services.md) | Use `LLM`, `Embedder`, `DocIntelligence`; never create an AI client. |
| R09 | [Authentication and tenancy](09-authentication.md) | JWT on every route; tenant scope from the token; one activity-log entry per write. |
| R10 | [Database only through `db.py`](10-database-db-py.md) | Every query runs through `src/core/lib/db.py`. |
| R11 | [DDL scripts for every table change](11-ddl-scripts.md) | Every table change is a script in `src/db/postgres/ddl/`. |
| R12 | [Queries from Pydantic models](12-pydantic-queries.md) | Variable SQL is built from a Pydantic model, never by string building. |

## Before every commit

```bash
uv run ruff check . && uv run ruff format --check src rules
uv run python rules/check_rules.py     # R02, R03, R04, R05, R07, R08, R09, R10, R11, R12 (the checkable parts)
uv run pytest                          # your project's tests in tests/
```

`check_rules.py` prints one line per violation, naming the rule file to read:

```
src/app/api/orders/routes.py:14: [R05] route `list_orders` has no try/except/finally with Meter.done()
```

R01, R06 and R07 are mostly a matter of judgement, so reviewers check them.

## Changing a rule

Rules change by pull request, in this folder, with the team's agreement. Update
`check_rules.py` in the same change when the rule can be checked.

**How the AI tools get the rules:**

- **One source:** the `NN-*.md` files in this folder.
- **Codex:** reads `AGENTS.md` at the project root. Codex does not follow links, so `AGENTS.md` contains every rule in full. It is **generated**: never edit it by hand.
- **Claude Code:** `CLAUDE.md` imports `AGENTS.md`, so both tools follow identical rules.

After editing a rule file, regenerate `AGENTS.md`:

```bash
uv run python rules/build_agents_md.py
```

`check_rules.py` fails in two cases:

- `AGENTS.md` is out of date.
- `AGENTS.md` is larger than 32 KB, the most Codex reads by default. If that happens, shorten the rules.
