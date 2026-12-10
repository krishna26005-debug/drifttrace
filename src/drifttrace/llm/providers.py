"""Provider interface + implementations. HTTP via httpx (injectable transport => testable without network)."""
from __future__ import annotations
import time
from dataclasses import dataclass
from typing import Optional
import httpx
from drifttrace.llm.config import LLMConfig


class LLMError(Exception):
    """Base class. Messages never contain credentials."""
    retryable = False


class LLMAuthError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    retryable = True

    def __init__(self, msg: str, retry_after: Optional[float] = None):
        super().__init__(msg)
        self.retry_after = retry_after


class LLMUnavailableError(LLMError):
    retryable = True


class LLMTimeoutError(LLMError):
    retryable = True


class LLMBadResponseError(LLMError):
    pass


class LLMBudgetExhausted(LLMError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    latency_ms: float
    attempts: int = 1


class LLMProvider:
    name = "base"

    def __init__(self, cfg: LLMConfig, transport: Optional[httpx.BaseTransport] = None, sleep=time.sleep):
        self.cfg, self._transport, self._sleep = cfg, transport, sleep

    def _once(self, system: str, user: str, max_tokens: int) -> tuple[str, Optional[int], Optional[int]]:
        raise NotImplementedError

    def complete(self, system: str, user: str, max_tokens: Optional[int] = None) -> LLMResponse:
        mt = min(max_tokens or self.cfg.max_output_tokens, self.cfg.max_output_tokens)
        t0, attempt = time.perf_counter(), 0
        while True:
            attempt += 1
            try:
                text, i, o = self._once(system, user, mt)
                return LLMResponse(text, self.cfg.model, i, o, round((time.perf_counter() - t0) * 1000, 1), attempt)
            except LLMError as e:
                if not e.retryable or attempt > self.cfg.max_retries:
                    raise
                delay = getattr(e, "retry_after", None) or self.cfg.backoff_base_seconds * (2 ** (attempt - 1))
                self._sleep(min(delay, 30.0))

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.cfg.timeout_seconds, transport=self._transport)

    @staticmethod
    def _raise_for(resp: httpx.Response) -> None:
        sc = resp.status_code
        if sc < 400:
            return
        if sc in (401, 403):
            raise LLMAuthError(f"provider rejected credentials (HTTP {sc}); check LLM_API_KEY")
        if sc == 429:
            ra = resp.headers.get("retry-after")
            raise LLMRateLimitError("provider rate limit (HTTP 429)", float(ra) if ra and ra.replace(".", "", 1).isdigit() else None)
        if sc >= 500 or sc == 529:
            raise LLMUnavailableError(f"provider unavailable (HTTP {sc})")
        raise LLMBadResponseError(f"provider rejected request (HTTP {sc})")


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    URL = "https://api.anthropic.com/v1/messages"

    def _once(self, system, user, max_tokens):
        url = (self.cfg.base_url.rstrip("/") + "/v1/messages") if self.cfg.base_url else self.URL
        try:
            with self._client() as c:
                r = c.post(url, headers={"x-api-key": self.cfg.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                           json={"model": self.cfg.model, "max_tokens": max_tokens, "temperature": 0, "system": system,
                                 "messages": [{"role": "user", "content": user}]})
        except httpx.TimeoutException as e:
            raise LLMTimeoutError("provider request timed out") from None
        except httpx.HTTPError as e:
            raise LLMUnavailableError(f"network error: {type(e).__name__}") from None
        self._raise_for(r)
        try:
            j = r.json()
            text = "".join(b.get("text", "") for b in j["content"] if b.get("type") == "text")
            u = j.get("usage", {})
            return text, u.get("input_tokens"), u.get("output_tokens")
        except Exception:
            raise LLMBadResponseError("unparseable provider response") from None


class OpenAICompatProvider(LLMProvider):
    """OpenAI Chat Completions-compatible endpoints: OpenAI, Groq, local Ollama (http://localhost:11434/v1), vLLM, ..."""
    name = "openai_compat"

    def _once(self, system, user, max_tokens):
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"content-type": "application/json"}
        if self.cfg.api_key:
            headers["authorization"] = f"Bearer {self.cfg.api_key}"
        try:
            with self._client() as c:
                r = c.post(url, headers=headers, json={"model": self.cfg.model, "max_tokens": max_tokens, "temperature": 0,
                                                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        except httpx.TimeoutException:
            raise LLMTimeoutError("provider request timed out") from None
        except httpx.HTTPError as e:
            raise LLMUnavailableError(f"network error: {type(e).__name__}") from None
        self._raise_for(r)
        try:
            j = r.json()
            u = j.get("usage", {})
            return j["choices"][0]["message"]["content"] or "", u.get("prompt_tokens"), u.get("completion_tokens")
        except Exception:
            raise LLMBadResponseError("unparseable provider response") from None


class MockProvider(LLMProvider):
    """Scripted provider for tests: ``responses`` is a list of strings or exceptions consumed in order."""
    name = "mock"

    def __init__(self, cfg: LLMConfig, responses: list, **kw):
        super().__init__(cfg, **kw)
        self.responses, self.calls = list(responses), []

    def _once(self, system, user, max_tokens):
        self.calls.append((system, user))
        r = self.responses.pop(0) if self.responses else "{}"
        if isinstance(r, Exception):
            raise r
        return r, 100, 50


def build_provider(cfg: LLMConfig, **kw) -> Optional[LLMProvider]:
    if not cfg.is_live():
        return None
    return {"anthropic": AnthropicProvider, "openai_compat": OpenAICompatProvider}[cfg.provider](cfg, **kw)
