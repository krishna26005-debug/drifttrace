from drifttrace.llm.config import LLMConfig
from drifttrace.llm.providers import build_provider
from drifttrace.llm.assistant import LLMAssistant


def build_assistant(cfg: LLMConfig | None = None, **kw):
    """Returns an LLMAssistant, or None (offline mode) when no live provider is configured."""
    cfg = cfg or LLMConfig.from_env()
    prov = build_provider(cfg, **kw)
    return LLMAssistant(prov, cfg) if prov else None
