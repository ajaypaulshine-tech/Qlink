# R08 — Cognitive services come from the lib

The LLM, embeddings and Document Intelligence clients are built **once**, in
`src/core/lib/cognitive/`. That code handles:

- key resolution from the vault
- rotating keys and failover
- retries and timeouts
- metering

Feature code **uses** them and never creates its own.

## In a route (FastAPI dependency)

```python
from src.core.lib.cognitive import LLM, DocIntelligence, Embedder


@router.post(SUMMARY.PATH)
async def summarise(body: SummaryIn, llm: LLM) -> SummaryOut:
    m = Meter(SUMMARY.METER_SUMMARISE)
    try:
        return await summary_service.summarise(body, llm)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
```

## In a service

Pass the client in from the route, or subclass `BaseLLM` for a service with its own prompt:

```python
from src.core.lib.cognitive.llm import BaseLLM, tool


class LeaveAssistant(BaseLLM):
    system_prompt = LEAVE.SYSTEM_PROMPT  # from default.py
    temperature = 0
```

Available methods:

- `ainvoke`, `astream`, `abatch`
- `with_structured_output(Model)`
- `bind_tools([...])` and `arun_tools(...)`
- `with_params(temperature=..., model=...)`
- `as_runnable()` for LCEL

Embeddings: `await embedder.aembed_documents(texts)` / `aembed_query(text)`. Documents: `await docintelligence.analyze(data, model_id=...)`.

## Rules

- **Never build an AI client.**
  - Don't import `openai`, `anthropic`, `langchain_openai`, `langchain_anthropic`, `langchain_community`, `azure.ai.*` and the like outside `src/core/lib/cognitive/`.
  - Don't call an AI REST API with `httpx`.
  - `langchain_core` types (messages, tools, prompts) may be imported anywhere.
- **Never read AI keys or endpoints in feature code.** They are resolved by the lib (R04).
- **Switching provider or model** is done in `.env` (`LLM_PROVIDER`, `LLM_MODEL`, ...), or per call with `with_params(...)`. Never in code.
- **Adding a provider or capability** is done in `src/core/lib/cognitive/` (`llm/factory.py` builds every chat model), with its constants in `default.py`, and is then available to every feature.
- **Prompts** are constants in `default.py` (R02) and are never logged (R06).
- **Token usage** is recorded by the lib for every LLM and embedding call (`<APP_CODE>_USAGE.log` and `APP_TOKEN_USAGE`). Don't count tokens yourself. Wrap a feature's calls in `with track_usage(operation="<feature>.<action>") as used:` to label them and read `used.total_tokens`.
- **Configuration errors:** if a service is not configured, the dependency raises 503 with a clear message. Don't catch that error to hide it.

**Checked by:** `rules/check_rules.py` (R08: AI SDK imports outside `core/lib/cognitive/`).
