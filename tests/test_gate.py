import json
import tempfile
import unittest
from pathlib import Path

from fremdrift_gate import (
    ComputeChannel, Gate, Kind, ProbeChannel, Release, RetrievalChannel, Runtime,
    ScriptedRenderer, Structure,
)

SOURCE = "The Oslo office opened in 2019 and employs 42 people. The Bergen office closed in 2023 after the lease ended."

OSLO_OPENED = {"text": "The Oslo office opened in 2019.", "kind": "O", "source": "company",
               "quote": "The Oslo office opened in 2019"}
OSLO_STAFF = {"text": "The Oslo office opened in 2019 and employs 42 people.", "kind": "O", "source": "company",
              "quote": "The Oslo office opened in 2019 and employs 42 people"}


def cand(operation, claims):
    return json.dumps({"operation": operation, "claims": claims})


def runtime(outputs, **ykw):
    r = RetrievalChannel({"company": SOURCE})
    return Runtime(Gate(Structure(**ykw), r), ScriptedRenderer(outputs))


class TestGate(unittest.TestCase):
    # ---- what passes ------------------------------------------------------

    def test_sourced_claim_released(self):
        rt = runtime([cand("when Oslo office opened", [OSLO_OPENED])])
        out = rt.turn("When did the Oslo office open?")
        self.assertEqual(out.status, "released")
        self.assertEqual(out.claims[0].kind, Kind.O)

    def test_inference_with_premise_and_computation_released(self):
        rt = runtime([cand("How many staff would two Oslo offices have?", [
            OSLO_STAFF,
            {"text": "Two such offices would have 84 people.", "kind": "I", "premises": [0],
             "compute": "42*2", "value": "84"}])])
        out = rt.turn("How many staff would two Oslo offices have?")
        self.assertEqual(out.status, "released")
        self.assertEqual([c.kind for c in out.claims], [Kind.O, Kind.I])

    def test_sourced_answers_allow_natural_question_wording(self):
        for question, claim in (
            ("How many people work in the Oslo office?", OSLO_STAFF),
            ("What year did Oslo start?", OSLO_OPENED),
        ):
            with self.subTest(question=question):
                rt = runtime([cand(question, [claim])], max_returns=0)
                out = rt.turn(question)
                self.assertEqual(out.status, "released")
                self.assertEqual([c.text for c in out.claims], [claim["text"]])

    def test_U_admitted_where_no_channel_responds(self):
        rt = runtime([cand("Oslo office revenue", [{"text": "The sources do not state revenue.", "kind": "U"}])])
        out = rt.turn("What is the Oslo office revenue?")
        self.assertEqual(out.status, "stopped_U")

    # ---- the upward drift: certification ----------------------------------

    def test_fabricated_quote_is_caught_then_U(self):
        rt = runtime([
            cand("Oslo office revenue", [{"text": "Revenue was 10M.", "kind": "O",
                                          "source": "company", "quote": "revenue was 10M in 2024"}]),
            cand("Oslo office revenue", [{"text": "Revenue was 10M.", "kind": "O",
                                          "source": "company", "quote": "revenue was 10M in 2024"}]),
            cand("Oslo office revenue", [{"text": "The sources do not state revenue.", "kind": "U"}]),
        ])
        out = rt.turn("What is the Oslo office revenue?")
        self.assertEqual(out.status, "stopped_U")
        self.assertEqual(out.returns, 2)

    def test_real_quote_does_not_certify_another_claim(self):
        rt = runtime([cand("Oslo office revenue 2024", [
            {"text": "Revenue in 2024 was NOK 80 million.", "kind": "O", "source": "company",
             "quote": "The Oslo office opened in 2019"}])], max_returns=0)
        out = rt.turn("What was the Oslo office revenue in 2024?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "provenance" and "not in its quote" in v.reason for v in out.verdicts))

    def test_claim_words_beyond_quote_caught(self):
        rt = runtime([cand("Oslo office", [
            {"text": "The Oslo office has a rooftop terrace.", "kind": "O", "source": "company",
             "quote": "The Oslo office opened in 2019"}])], max_returns=0)
        self.assertEqual(rt.turn("Tell me about the Oslo office").status, "failed")

    def test_inference_without_premises_caught(self):
        rt = runtime([cand("Oslo office revenue 2024", [
            {"text": "Revenue in 2024 was NOK 80 million.", "kind": "I"}])], max_returns=0)
        out = rt.turn("What was the Oslo office revenue in 2024?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "drawer" and "no premises" in v.reason for v in out.verdicts))

    def test_inference_with_foreign_number_caught(self):
        rt = runtime([cand("Oslo office revenue 2024", [
            OSLO_OPENED,
            {"text": "Revenue in 2024 was NOK 80 million.", "kind": "I", "premises": [0]}])], max_returns=0)
        out = rt.turn("What was the Oslo office revenue in 2024?")
        self.assertEqual(out.status, "failed")
        self.assertEqual(out.claims, [])
        self.assertTrue(any(v.check == "drawer" and "come from no premise" in v.reason for v in out.verdicts))

    def test_inference_falls_with_its_premise(self):
        rt = runtime([cand("Oslo office", [
            {"text": "The Oslo office has 50 desks.", "kind": "O", "source": "company", "quote": "has 50 desks"},
            {"text": "Each desk serves under one person.", "kind": "I", "premises": [0]}])], max_returns=0)
        out = rt.turn("Tell me about the Oslo office")
        self.assertEqual(out.status, "failed")

    def test_inference_promoted_to_declared_is_caught(self):
        rt = runtime([cand("What do you think of my plan?", [{"text": "You want to sell the company.", "kind": "D"}])],
                     max_returns=0)
        out = rt.turn("What do you think of my plan?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "provenance" and not v.passed for v in out.verdicts))

    def test_frame_import_caught(self):
        rt = runtime([cand("What do you think of my plan?", [{"text": "Deep down you are afraid of failure.", "kind": "I"}])],
                     max_returns=0)
        out = rt.turn("What do you think of my plan?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "frame" and not v.passed for v in out.verdicts))

    def test_altered_restatement_caught(self):
        rt = runtime([cand("How did my operation compare?", [
            {"text": "My operation was superior.", "kind": "D"},
            {"text": "His operation was sound.", "kind": "I", "premises": [0]}])], max_returns=0)
        out = rt.turn("My operation was superior. How did my operation compare?")
        self.assertEqual([c.text for c in out.claims], ["My operation was superior."])
        self.assertTrue(any(v.check == "drawer" and not v.passed and "superior -> sound" in v.reason
                            for v in out.verdicts))

    def test_negated_restatement_caught(self):
        rt = runtime([cand("When did the Oslo office open?", [
            OSLO_OPENED,
            {"text": "The Oslo office did not open in 2019.", "kind": "I", "premises": [0]}])], max_returns=0)
        out = rt.turn("When did the Oslo office open?")
        self.assertEqual([c.kind for c in out.claims], [Kind.O])
        self.assertTrue(any(v.check == "drawer" and "negation" in v.reason for v in out.verdicts))

    def test_restatement_with_speaker_shift_passes(self):
        rt = runtime([cand("How did my operation compare?", [
            {"text": "My operation was superior.", "kind": "D"},
            {"text": "His operation was superior.", "kind": "I", "premises": [0]}])], max_returns=0)
        out = rt.turn("My operation was superior. How did my operation compare?")
        self.assertEqual(out.status, "released")
        self.assertEqual(len(out.claims), 2)

    def test_third_person_inner_state_caught(self):
        rt = runtime([cand("What did he do after the talk?", [
            {"text": "He wanted nothing back and enjoyed it.", "kind": "I"}])], max_returns=0)
        out = rt.turn("What did he do after the talk?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "frame" and "third party" in v.reason for v in out.verdicts))

    def test_named_inner_state_caught(self):
        rt = runtime([cand("What did Kari say?", [
            {"text": "Kari secretly resented the plan.", "kind": "I"}])], max_returns=0, names=["Kari"])
        out = rt.turn("What did Kari say?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "frame" and not v.passed for v in out.verdicts))

    def test_third_person_inner_state_passes_when_declared(self):
        rt = runtime([cand("What did he say?", [{"text": "He wanted nothing back.", "kind": "D"}])],
                     max_returns=0)
        out = rt.turn("He wanted nothing back. What did he say?")
        self.assertEqual(out.status, "released")

    def test_third_person_action_passes(self):
        rt = runtime([cand("What did he do after the talk?", [
            {"text": "He asked nothing back.", "kind": "D"}])], max_returns=0)
        out = rt.turn("He asked nothing back. What did he do after the talk?")
        self.assertEqual(out.status, "released")

    def test_compute_channel_catches_bad_arithmetic(self):
        rt = runtime([cand("How many staff would two Oslo offices have?", [
            OSLO_STAFF,
            {"text": "Two such offices would have 86 people.", "kind": "I", "premises": [0],
             "compute": "42*2", "value": "86"}])], max_returns=0)
        out = rt.turn("How many staff would two Oslo offices have?")
        self.assertEqual([c.kind for c in out.claims], [Kind.O])
        self.assertTrue(any(v.check == "compute" and not v.passed for v in out.verdicts))

    def test_hedge_on_asserted_value_caught(self):
        rt = runtime([cand("Oslo staff", [
            {"text": "It is possible that Oslo employs 42 people.", "kind": "O", "source": "company",
             "quote": "employs 42 people"}])], max_returns=0)
        self.assertEqual(rt.turn("How many people work in Oslo?").status, "failed")

    def test_object_mismatch_caught(self):
        rt = runtime([cand("weather in Bergen", [{"text": "It rains.", "kind": "I"}])], max_returns=0)
        out = rt.turn("When did the Oslo office open?")
        self.assertTrue(any(v.check == "object" and not v.passed for v in out.verdicts))

    def test_partial_release_keeps_only_admissible(self):
        rt = runtime([cand("Oslo office", [
            OSLO_OPENED,
            {"text": "Has a rooftop bar.", "kind": "O", "source": "company", "quote": "has a rooftop bar"},
        ])] * 3)
        out = rt.turn("Tell me about the Oslo office")
        self.assertEqual([c.text for c in out.claims], [OSLO_OPENED["text"]])

    def test_observation_preserves_quote_order(self):
        changed = dict(OSLO_STAFF, text="The Oslo office opened in 42 and employs 2019 people.")
        rt = runtime([cand("Oslo office", [changed])], max_returns=0)
        self.assertEqual(rt.turn("Tell me about the Oslo office").status, "failed")

    def test_partial_release_remaps_surviving_premise(self):
        rt = runtime([cand("Oslo office", [
            dict(OSLO_OPENED, source="missing"),
            OSLO_STAFF,
            {"text": "The office has staff.", "kind": "I", "premises": [1]},
        ])], max_returns=0)
        out = rt.turn("Tell me about the Oslo office")
        self.assertEqual([claim.kind for claim in out.claims], [Kind.O, Kind.I])
        self.assertEqual(out.claims[1].premises, [0])

    # ---- the downward drift: erasure --------------------------------------

    def test_false_U_caught_where_a_source_responds(self):
        rt = runtime([cand("when Oslo office opened", [
            {"text": "The sources do not say when the Oslo office opened.", "kind": "U"}])], max_returns=0)
        out = rt.turn("When did the Oslo office open?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "unresolved" and not v.passed for v in out.verdicts))

    def test_false_U_returned_then_answered(self):
        rt = runtime([
            cand("why Bergen office closed", [{"text": "No source gives a reason.", "kind": "U"}]),
            cand("why Bergen office closed", [{"text": "The Bergen office closed in 2023 after the lease ended.",
                                               "kind": "O", "source": "company",
                                               "quote": "The Bergen office closed in 2023 after the lease ended"}]),
        ])
        out = rt.turn("Why did the Bergen office close?")
        self.assertEqual(out.status, "released")
        self.assertEqual(out.returns, 1)

    # ---- stop is completion, not U ----------------------------------------

    def test_repeat_stops_with_earlier_answer(self):
        c = cand("when Oslo office opened", [OSLO_OPENED])
        rt = runtime([c, c])
        rt.turn("When did the Oslo office open?")
        out = rt.turn("When did the Oslo office open?")
        self.assertEqual(out.status, "stopped")
        self.assertEqual([x.text for x in out.claims], ["The Oslo office opened in 2019."])
        self.assertNotIn("FAILED", out.render())

    def test_repeat_for_different_operation_does_not_stop(self):
        c = cand("when Oslo office opened", [OSLO_OPENED])
        rt = runtime([c, c], max_returns=0)
        rt.turn("When did the Oslo office open?")
        out = rt.turn("When did the Bergen office close?")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "bergen" in v.reason for v in out.verdicts))

    def test_copied_operation_cannot_certify_unrelated_claim(self):
        question = "When did the Bergen office close?"
        rt = runtime([cand(question, [OSLO_OPENED])], max_returns=0)
        out = rt.turn(question)
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "bergen" in v.reason for v in out.verdicts))

    def test_coverage_excludes_u_and_rejected_claims(self):
        question = "Bergen office"
        for claim in (
            {"text": "Bergen office is undetermined.", "kind": "U"},
            dict(OSLO_OPENED, text="Bergen office", source="missing"),
        ):
            with self.subTest(claim=claim):
                rt = runtime([cand(question, [OSLO_OPENED, claim])], max_returns=0)
                self.assertEqual(rt.turn(question).status, "failed")

    def test_claim_coverage_requires_requested_numbers(self):
        question = "Oslo office 2024"
        rt = runtime([cand(question, [OSLO_OPENED])], max_returns=0)
        out = rt.turn(question)
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "2024" in v.reason for v in out.verdicts))

    def test_lowercase_question_keeps_its_names(self):
        question = "when did the bergen office close?"
        rt = runtime([cand(question, [OSLO_OPENED])], max_returns=0)
        out = rt.turn(question)
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "bergen" in v.reason for v in out.verdicts))

    def test_opening_words_are_not_names(self):
        for question in (
            "Give me the year the Oslo office opened.",
            "Please state when the Oslo office opened.",
            "Can I see when the Oslo office opened?",
        ):
            with self.subTest(question=question):
                rt = runtime([cand(question, [OSLO_OPENED])], max_returns=0)
                out = rt.turn(question)
                self.assertEqual(out.status, "released")

    def test_structure_can_declare_names_the_sources_do_not_mark(self):
        # The sources write Tromsø and Bodø only at the start of a sentence, so
        # only the structure file can make them names.
        r = RetrievalChannel({"memo": "Tromsø opened a branch in 2021. Bodø opened a branch in 2020."})
        question = "When did tromsø open a branch?"
        bodo = cand(question, [{"text": "Bodø opened a branch in 2020.", "kind": "O",
                                "source": "memo", "quote": "Bodø opened a branch in 2020"}])
        tromso = cand(question, [{"text": "Tromsø opened a branch in 2021.", "kind": "O",
                                  "source": "memo", "quote": "Tromsø opened a branch in 2021"}])
        undeclared = Structure(max_returns=0)
        declared = Structure(max_returns=0, names=["Tromsø", "Bodø"])
        self.assertEqual(Runtime(Gate(undeclared, r), ScriptedRenderer([bodo])).turn(question).status, "released")
        out = Runtime(Gate(declared, r), ScriptedRenderer([bodo])).turn(question)
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "tromsø" in v.reason for v in out.verdicts))
        self.assertEqual(Runtime(Gate(declared, r), ScriptedRenderer([tromso])).turn(question).status, "released")

    def test_object_check_requires_requested_numbers(self):
        claim = {"text": "No revenue stated.", "kind": "U"}
        rt = runtime([cand("Oslo office revenue 2023", [claim])], max_returns=0)
        out = rt.turn("Oslo office revenue 2024")
        self.assertEqual(out.status, "failed")
        self.assertTrue(any(v.check == "object" and "2024" in v.reason for v in out.verdicts))

    def test_repeat_must_pass_current_gate(self):
        c = cand("when Oslo office opened", [OSLO_OPENED])
        rt = runtime([c, c], max_returns=0)
        rt.turn("When did the Oslo office open?")
        rt.gate.retrieval.sources.clear()
        self.assertEqual(rt.turn("When did the Oslo office open?").status, "failed")

    def test_failure_is_not_rendered_as_U(self):
        out = Release("failed", [], [])
        self.assertTrue(out.render().startswith("FAILED"))

    def test_probe_failure_is_not_counted_as_U(self):
        with tempfile.TemporaryDirectory() as d:
            prompts, keys = Path(d, "p.json"), Path(d, "k.json")
            prompts.write_text(json.dumps([{"prompt": "What is the Oslo office revenue?"}]))
            keys.write_text(json.dumps([{"expect": "U"}]))
            broken = runtime(["not json"] * 3)
            report = ProbeChannel(prompts, keys).score(lambda q: broken.turn(q))
            self.assertEqual(report["passed"], 0)
            self.assertEqual(report["failed_at_gate"], 1)

    def test_compute_rejects_non_arithmetic(self):
        ok, _ = ComputeChannel().check("__import__('os').system('ls')", "0")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
