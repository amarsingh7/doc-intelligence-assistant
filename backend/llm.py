"""Generate text with a local LLM served by Ollama (https://ollama.com).

The rest of the app only calls `generate(prompt) -> str`. Moving to a hosted
API later means writing one more small class with the same method.
"""
import logging
from typing import Protocol

import httpx2 as httpx

logger = logging.getLogger(__name__)

# Chosen in Week 5 by measuring answers on eval/questions.json
# (see docs/weeks/week-05-rag-answers.md).
DEFAULT_MODEL = "llama3.2:3b"
# 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 first and
# waits about 2 s before falling back (measured in Week 4).
DEFAULT_URL = "http://127.0.0.1:11434"


class LLMError(RuntimeError):
    """The LLM could not answer: not running, model not downloaded, or too slow."""


class LLM(Protocol):
    def generate(self, prompt: str) -> str: ...


class OllamaLLM:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_URL,
        timeout: float = 180.0,
        context_tokens: int = 4096,
    ):
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        # Ollama silently cuts a prompt longer than this from the START, which
        # is where our rules are. app/ask.py caps passages so prompts stay well under it.
        self.context_tokens = context_tokens
        self.last_stats: dict = {}

    def generate(self, prompt: str) -> str:
        try:
            response = httpx.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,  # one JSON reply instead of a token stream
                    # temperature 0: same prompt, same answer. Needed for a repeatable eval.
                    "options": {"temperature": 0, "num_ctx": self.context_tokens},
                },
                timeout=self.timeout,
            )
        except httpx.TimeoutException as e:  # check first: it is also a TransportError
            raise LLMError(f"The LLM took longer than {self.timeout:.0f} s.") from e
        except httpx.TransportError as e:
            raise LLMError(f"Cannot reach Ollama at {self.base_url}. Is it running?") from e

        if response.status_code == 404:
            raise LLMError(f"Ollama has no model {self.model!r}. Run: ollama pull {self.model}")
        if response.status_code != 200:
            raise LLMError(f"Ollama returned {response.status_code}: {response.text[:200]}")

        data = response.json()
        # Ollama reports durations in nanoseconds. Kept for eval/evaluate_answers.py.
        self.last_stats = {
            "load_s": data.get("load_duration", 0) / 1e9,
            "prompt_tokens": data.get("prompt_eval_count", 0),
            "prompt_s": data.get("prompt_eval_duration", 0) / 1e9,
            "answer_tokens": data.get("eval_count", 0),
            "answer_s": data.get("eval_duration", 0) / 1e9,
        }
        logger.info(
            "LLM %s: load %.1f s, read %d prompt tokens in %.1f s, wrote %d tokens in %.1f s",
            self.model, *self.last_stats.values(),
        )
        return data["response"].strip()

    def check(self) -> str | None:
        """Is Ollama reachable, and does it have the model? Returns the problem, or None.

        Only for a warning at startup (a common Docker mistake is a wrong
        OLLAMA_URL); /ask still reports problems itself when it runs.
        """
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=3)  # lists local models
        except httpx.TransportError:
            return f"Cannot reach Ollama at {self.base_url}. Is it running?"
        try:
            models = response.json()["models"] if response.status_code == 200 else None
        except (ValueError, KeyError, TypeError):
            models = None
        if models is None:  # e.g. OLLAMA_URL points at some other server
            return f"{self.base_url} answered {response.status_code}, but not like Ollama does"
        names = {m.get("name") for m in models}
        # "llama3.2" means "llama3.2:latest" to Ollama.
        if self.model not in names and f"{self.model}:latest" not in names:
            return f"Ollama has no model {self.model!r}. Run: ollama pull {self.model}"
        return None
