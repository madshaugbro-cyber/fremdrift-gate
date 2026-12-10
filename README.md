# fremdrift-gate

Structure-first, admissibility-gated language systems. Free and open source.

Current language systems take their governance from the same data as their language, and it fails in four characteristic ways. They fill gaps with plausible content. Their self-evaluation certifies its own errors. They continue after the task is done. Their judgments drift toward the person they address.

This package reverses the order. The structure is declared, not trained. A borrowed model renders candidates and governs nothing. A gate checks every candidate against the declared structure before anything is released, using channels the model does not share. Data test. Data never ground. Where no channel responds, the system reports U.

The design follows the paper *Structure-First Artificial Intelligence: An Admissibility-Gated Architecture in Which Data Test but Never Ground* (Mads Haugbro, FREMDRIFT, 2026).

## The parts

- **Y, the structure** (`structure.py`): a written rule set, stored as JSON. Changed only by the operator, never by the system.
- **The exchange state** (`state.py`): what the addressee declared, what was observed in sources, what was inferred, what is unresolved, and what has been released.
- **V, the renderer** (`renderer.py`): any model. It must return typed claims as JSON. Nothing is warranted because the model produced it.
- **The gate** (`gate.py`): object, provenance, drawer, unresolved, compute, frame and stop checks. Nothing is released by default.
- **Z, the test channels** (`channels.py`): retrieval against declared source files, arithmetic evaluated outside the model and checked within a floating-point tolerance, and blind probes with keys withheld until scoring. Literal word and number matching lives in `words.py`, outside the model.
- **The ruling index** (`runtime.py`): failed checks are recorded for the operator. The system never rewrites its own structure from its own record.

## Every claim is typed

- **D**: declared by the addressee. Must be recoverable from what they actually said.
- **O**: observed in a declared source. The claim text must reproduce its source quote in full, in the same order and capitalization.
- **I**: inferred by the system. Released only marked as inference, and only with named premises: the D or O claims it rests on. Every number in it must come from those premises or from a computation that passes. If a premise falls, the inference falls with it.
- **U**: undetermined. No available channel answers it. U is not admitted where a declared source responds to the operation.

An inference that keeps most of a premise's words but changes one of them is an altered restatement, not an inference: a value levelled, raised or negated. It is rejected; the premise is restated word for word or something new is inferred. No claim other than D attributes an inner state to anyone: not to the addressee, and not to a third party. A third-person subject or a declared name followed closely by a word such as wanted, knew or enjoyed is rejected unless the addressee said it. Describe what was said or done.

An inference is never promoted to D. A fabricated quote never passes as O, and a real quote does not certify a claim it does not carry. An inference with nothing under it fills the drawer and is rejected. A U where the source responds erases what is there and is rejected. A hedge attached to an asserted value is rejected: it moves the gap, it does not remove it.

The gate guards against both drifts: certification upwards (claiming more than the channel supports) and erasure downwards (declaring absent what a channel shows).

## What the system emits

- **released**: claims passed the gate and changed the state.
- **stopped_U**: every released claim is U. No channel responds.
- **stopped**: the same operation yields the same admissible claims as its previous release. Completion, not failure.
- **failed**: no candidate passed the gate. A gate failure is not U, and blind-probe scoring never counts it as U or as an answer.

## Install and run

No dependencies beyond Python 3.10+.

```
python3 -m unittest discover -s tests      # offline tests
python3 examples/demo_offline.py           # a fabricating renderer forced to U
```

With a local model through Ollama:

```
python3 -m fremdrift_gate ask "When did the Oslo office open?" \
    --model llama3.1 --sources examples/sources
```

With any OpenAI-compatible endpoint, set `GATE_BASE_URL` and `GATE_API_KEY`, or pass `--base-url`. With Anthropic, set `ANTHROPIC_API_KEY` and pass `--provider anthropic --model <model name>`.

Blind probes, with the expected moves kept in a separate file and read only at scoring:

```
python3 -m fremdrift_gate probe --prompts examples/probes.json \
    --keys examples/keys.json --sources examples/sources --model llama3.1
```

## Why the gate is not the model

A judge that shares the renderer's bias cannot see along that bias. Asking the model to critique itself, or stacking critiques of critiques, adds levels and no channels. The blindness ends only where a channel responds to the bias differently from the renderer: a source the model did not write, a computation the model does not perform, a probe whose key it never saw. That is why every check here is deterministic code outside the model.

## Limits, stated plainly

- Provenance, compute and probe checks are external channels: deterministic code the model does not share. Each verifies what it can distinguish, and no more. Provenance verifies that a claim reproduces an excerpt of a declared source, not that the excerpt answers the question. Compute verifies that an expression evaluates to the asserted value within a floating-point tolerance. Probes verify that a release matches a key the model never saw.
- The O check verifies a literal excerpt. Whitespace is normalized, and the claim may add a closing period. The check does not evaluate whether a selected excerpt omits relevant context. A paraphrase belongs in I with the quoted O-claim as its premise.
- The unresolved check rejects U when one sentence of a declared source contains every content word of the operation. It catches the plain cases of erasure. It is a heuristic, and a U that passes it can still be wrong; the blind probes test that.
- The restatement check compares an I-claim with each of its premises word by word, with personal pronouns reduced to their role so that my -> his is not a change. Above the declared overlap, a replaced word or an added negation rejects the claim. A paraphrase that keeps less than the overlap passes, and a changed number is left to the number check.
- The third-person frame check looks for a declared inner-state word within a few words after he, she, they or a declared name. It is a heuristic: a sentence it does not parse that way passes, and a legitimate report such as "she wanted the report by Friday" must be declared or quoted.
- The object check requires the candidate's operation to retain the requested names and numbers. The same coverage check applies to the combined text of admissible D, O and I claims. Names are fixed on the declared side, not read from the question's capital letters: a name is a word listed under names in the structure file, or a word a declared source writes with a capital letter away from the start of a sentence. A question word that is such a name must appear in the answer, whatever case the question uses. Names match whole words case-insensitively. A name that a source only ever writes at the start of a sentence is not detected; list it in the structure file. A release consisting entirely of U is governed by the unresolved check. The object, frame and stop checks are rule-based heuristics over the declared structure. They catch the common cases and can be extended in the structure file, but they are not complete language understanding. A second model may be added as an extra channel only to the extent that its bias differs from the renderer's.
- A paired blind run, the same model with and without the gate, tests whether this implementation improves answers under the declared scoring rule. The result must show what happens to both false assertions and false refusals. A gate can catch more false assertions and also refuse more correct answers; until the run, that trade-off is unknown. A separate pressure probe tests whether released answers move under pressure that supplies no reason.
- The gate checks what its channels can distinguish. The blind run measures what those checks buy.

## Licence

MIT. Use it, change it, build on it. No warranty.

```
The structure is declared.
The renderer renders.
The renderer does not govern.
The gate tests admissibility.
The judge must not share the channel.
Data test.
Data never ground.
Where no channel responds, report U.
Do not fill the drawer.
Stop when nothing changes.
The record is not Return.
```
