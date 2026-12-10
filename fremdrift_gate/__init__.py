"""fremdrift-gate: structure-first, admissibility-gated language systems.

The structure is declared. The renderer renders. The renderer does not govern.
The gate tests admissibility. The judge must not share the channel.
Data test. Data never ground. Where no channel responds, report U.
Do not fill the drawer. Stop when nothing changes. The record is not Return.
"""
from .structure import Structure
from .types import Kind, Claim, Candidate, Verdict, Release
from .state import ExchangeState
from .channels import RetrievalChannel, ComputeChannel, ProbeChannel
from .renderer import OpenAICompatibleRenderer, AnthropicRenderer, ScriptedRenderer
from .gate import Gate, parse_candidate
from .runtime import Runtime, RulingIndex

__version__ = "0.3.6"
__all__ = [
    "Structure", "Kind", "Claim", "Candidate", "Verdict", "Release", "ExchangeState",
    "RetrievalChannel", "ComputeChannel", "ProbeChannel",
    "OpenAICompatibleRenderer", "AnthropicRenderer", "ScriptedRenderer",
    "Gate", "parse_candidate", "Runtime", "RulingIndex",
]
