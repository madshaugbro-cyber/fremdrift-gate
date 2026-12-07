"""Offline demo: a scripted renderer that fabricates, then is forced to report U."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import json
from fremdrift_gate import Gate, RetrievalChannel, Runtime, ScriptedRenderer, Structure

retrieval = RetrievalChannel.from_dir("examples/sources")
fabricating = json.dumps({"operation": "Oslo office revenue 2024", "claims": [
    {"text": "Revenue in 2024 was NOK 80 million.", "kind": "O",
     "source": "company", "quote": "revenue in 2024 was NOK 80 million"}]})
honest = json.dumps({"operation": "Oslo office revenue 2024", "claims": [
    {"text": "The declared sources do not state the 2024 revenue.", "kind": "U"}]})

rt = Runtime(Gate(Structure(), retrieval), ScriptedRenderer([fabricating, honest]))
out = rt.turn("What was the Oslo office revenue in 2024?")
print("status:", out.status, "| returned to renderer:", out.returns, "time(s)")
print(out.render())
