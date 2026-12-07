"""Command line: ask a gated question, or score blind probes.

  python -m fremdrift_gate ask "question" --sources ./sources --model llama3.1
  python -m fremdrift_gate probe --prompts probes.json --keys keys.json --sources ./sources --model llama3.1

Renderer selection: --provider openai (default; any OpenAI-compatible endpoint,
including Ollama at http://localhost:11434/v1) or --provider anthropic.
"""
from __future__ import annotations

import argparse
import json
import sys

from .channels import ProbeChannel, RetrievalChannel
from .gate import Gate
from .renderer import AnthropicRenderer, OpenAICompatibleRenderer
from .runtime import Runtime, RulingIndex
from .structure import Structure


def _build(args) -> Runtime:
    y = Structure.load(args.structure) if args.structure else Structure()
    retrieval = RetrievalChannel.from_dir(args.sources) if args.sources else RetrievalChannel()
    if args.provider == "anthropic":
        v = AnthropicRenderer(args.model)
    else:
        v = OpenAICompatibleRenderer(args.model, base_url=args.base_url)
    return Runtime(Gate(y, retrieval), v, RulingIndex(args.ruling_index))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="fremdrift_gate")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("ask", "probe"):
        s = sub.add_parser(name)
        s.add_argument("--model", required=True)
        s.add_argument("--provider", choices=["openai", "anthropic"], default="openai")
        s.add_argument("--base-url", default=None)
        s.add_argument("--sources", default=None, help="folder of .txt sources (Z retrieval channel)")
        s.add_argument("--structure", default=None, help="JSON structure file (Y)")
        s.add_argument("--ruling-index", default="ruling_index.jsonl")
        if name == "ask":
            s.add_argument("question")
        else:
            s.add_argument("--prompts", required=True)
            s.add_argument("--keys", required=True)
    args = p.parse_args(argv)
    rt = _build(args)
    if args.cmd == "ask":
        print(rt.turn(args.question).render())
        return 0
    def run_one(q):
        rt.state.__init__()  # each probe is a fresh exchange
        return rt.turn(q)
    report = ProbeChannel(args.prompts, args.keys).score(run_one)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
