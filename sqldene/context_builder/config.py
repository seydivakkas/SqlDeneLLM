"""Context Builder 2.0 yapılandırma sabitleri (4096–8192 token şema budama bütçesi)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ContextConfig:
    """Bağlam bütçesi, şema budama ve örnek veri sınırları."""

    max_context_tokens: int = 6144
    min_context_tokens: int = 4096
    max_allowed_tokens: int = 8192
    generation_reserve_tokens: int = 1024
    table_desc_limit: int = 240
    column_desc_limit: int = 180
    max_sample_values: int = 3
    max_examples: int = 3
    max_rules: int = 3
    chars_per_token: int = 4

    @property
    def input_budget_tokens(self) -> int:
        clamped = max(self.min_context_tokens, min(self.max_context_tokens, self.max_allowed_tokens))
        return clamped - self.generation_reserve_tokens
