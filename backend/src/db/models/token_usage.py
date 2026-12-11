"""Row of APP_TOKEN_USAGE (DDL 01): one LLM / embedding provider call."""

from src.db.models import AuditFields


class TokenUsageRow(AuditFields):
    usage_id: int
    request_id: str | None = None
    user_email: str | None = None
    service: str
    operation: str
    provider: str
    model: str
    key_slot: int
    item_count: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int
    reasoning_tokens: int
