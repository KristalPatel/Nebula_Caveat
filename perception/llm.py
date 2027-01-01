"""Talks to a free local model through Ollama (https://ollama.com). Used only to DRAFT templates."""
from __future__ import annotations
import json
import os
import urllib.request

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("CAVEAT_LLM", "qwen2.5:3b")


class LLMUnavailable(RuntimeError):
    pass


def ask_json(prompt: str, schema: dict, timeout: int = 300) -> dict:
    """Send one prompt and get back JSON in the shape of `schema`."""
    body = {"model": MODEL, "prompt": prompt, "format": schema, "stream": False, "options": {"temperature": 0}}
    req = urllib.request.Request(f"{URL}/api/generate", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(json.load(r)["response"])
    except (OSError, ValueError, KeyError) as e:     # not running, model missing, or bad reply
        raise LLMUnavailable(f"The local LLM is not available ({type(e).__name__}). "
                             f"Start Ollama and run: ollama pull {MODEL}") from e
