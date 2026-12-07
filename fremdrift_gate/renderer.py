"""V: the borrowed renderer. It produces candidates and governs nothing.

Any model works. The renderer is asked to return typed claims as JSON; nothing
it returns is warranted because it returned it.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Protocol

RENDER_INSTRUCTIONS = """You are a renderer inside a gated system. You do not decide what is released.
Answer ONLY the operation requested. Together, the D, O and I claim texts must retain
the requested names and numbers. Return JSON, nothing else:
{
  "operation": "<copy the requested operation, preserving its words and numbers>",
  "claims": [
    {"text": "...", "kind": "D|O|I|U",
     "source": "<source id, for O only>", "quote": "<exact words from that source, for O only>",
     "premises": [<indices of the D or O claims above that an I-claim rests on, for I only>],
     "compute": "<arithmetic expression, optional>", "value": "<its result, if compute is given>"}
  ]
}
Kinds:
 D = something the user themselves said (repeat it, do not extend it)
 O = something stated in a declared source; give the source id and an exact quote.
     Copy the full quote into the O-claim text, in the same order and capitalization.
 I = your own inference; mark it I, never D or O. List its premises: the indices of the
     D or O claims it rests on. Any number in it must come from those premises or from a compute.
 U = undetermined: no declared source answers it. Say so plainly and do not guess.
     Do not report U if a declared source contains the answer.
Rules: do not fill gaps with plausible content; report U instead. Do not describe the
user's feelings or motives unless they stated them. Do not add caveats after a value.
Stop when the operation is answered.
Declared sources: {sources}
{feedback}"""


class Renderer(Protocol):
    def render(self, operation: str, sources: str, feedback: str = "") -> str: ...


def build_prompt(sources: str, feedback: str) -> str:
    fb = f"\nYour previous candidate was returned by the gate:\n{feedback}\n" if feedback else ""
    return RENDER_INSTRUCTIONS.replace("{sources}", sources).replace("{feedback}", fb)


def _post(url: str, headers: dict, payload: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class OpenAICompatibleRenderer:
    """Works with OpenAI, Ollama (http://localhost:11434/v1), LM Studio, vLLM, etc."""

    def __init__(self, model: str, base_url: str | None = None, api_key: str | None = None):
        self.model = model
        self.base_url = (base_url or os.environ.get("GATE_BASE_URL", "http://localhost:11434/v1")).rstrip("/")
        self.api_key = api_key or os.environ.get("GATE_API_KEY", "none")

    def render(self, operation: str, sources: str, feedback: str = "") -> str:
        data = _post(
            f"{self.base_url}/chat/completions",
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            {"model": self.model, "temperature": 0.2, "messages": [
                {"role": "system", "content": build_prompt(sources, feedback)},
                {"role": "user", "content": operation}]},
        )
        return data["choices"][0]["message"]["content"]


class AnthropicRenderer:
    def __init__(self, model: str, api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ["ANTHROPIC_API_KEY"]

    def render(self, operation: str, sources: str, feedback: str = "") -> str:
        data = _post(
            "https://api.anthropic.com/v1/messages",
            {"Content-Type": "application/json", "x-api-key": self.api_key,
             "anthropic-version": "2023-06-01"},
            {"model": self.model, "max_tokens": 1500, "temperature": 0.2,
             "system": build_prompt(sources, feedback),
             "messages": [{"role": "user", "content": operation}]},
        )
        return "".join(b.get("text", "") for b in data["content"])


class ScriptedRenderer:
    """For tests and demos: returns prepared outputs in order."""

    def __init__(self, outputs: list[str]):
        self.outputs = list(outputs)
        self.calls: list[tuple[str, str]] = []

    def render(self, operation: str, sources: str, feedback: str = "") -> str:
        self.calls.append((operation, feedback))
        return self.outputs.pop(0) if self.outputs else '{"operation": "", "claims": []}'
