"""Small model-free checks. No network, CUDA, tokenizers or CAD process."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from check_client import Local as ExistingClientTests
from dispatch import dispatch
from run_board import operation
from experience import Experience
from instruction import prompt
from guard_benchmark import guarded as frozen_guard
from guard_regression import guarded as current_guard
from policy_router import EDITABLE, ROUTE
from benchmark import inputs, submit, score_geom, score_intent


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boards, cls.tasks = inputs()

    def test_scores(self):
        predictions = submit(ROOT / "benchmark/geometry_tuned_four.jsonl")
        report = score_geom(self.boards, predictions)
        self.assertEqual([report[k]["boards"] for k in ("test", "wide")], [64, 31])
        del predictions["wide_015"]
        with self.assertRaises(ValueError):
            score_geom(self.boards, predictions)

    def test_instruction_set(self):
        for name, n in (("typed_raw",328),("typed_exact",389),("typed_ngram",453)):
            answers = submit(ROOT / f"benchmark/intent_{name}.jsonl")
            self.assertEqual(score_intent(self.tasks,answers)["fresh"]["correct"],n)

    def test_rules_and_hold(self):
        lib = Experience(EDITABLE)
        for sample, mode, answer in [
            ("route", "rules", "CDBACADACDBAAACC"),
            ("default", "auto", "ABDDADDCBADCBBDC"),
            ("override", "auto", "CCCCAADDCCCBBBAD"),
            ("hold", "rules", None)
        ]:
            with self.subTest(sample=sample):
                rec, layout = operation(load(f"examples/{sample}.json"), lib, "ngram", dispatch_mode=mode)
                self.assertEqual(rec["commands"], answer)
                self.assertEqual(layout is None, answer is None)
                if layout:
                    self.assertTrue(layout.checks()["valid"])
                if "demand" in rec:
                    self.assertEqual(rec["demand"]["model_requests"], 0)
        example = load("examples/route.json")
        example["fields"][0] = ["......"]*4
        rec, layout = operation(example, lib, "ngram", dispatch_mode="rules")
        self.assertIsNone(layout)
        self.assertIsNone(rec["commands"])


class Dispatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Experience(ROOT / "data/challenge/library.json")
        cls.records = [
            dict(query=r["project"], net=r["net"], text=r["text"], retrieval=cls.lib.lookup(r["project"]))
            for r in load("data/challenge/requests.json")
        ]

    def test_empty_and_explicit(self):
        no_model = Mock(side_effect=AssertionError("Unexpected model invocation"))
        self.assertEqual(dispatch([],self.lib,predict=no_model)["model_requests"], 0)
        rows = [dict(query="空项目", net="SIG1", text="暂停布线", retrieval=self.lib.lookup("空项目"))]
        demand = dispatch(rows,self.lib,predict=no_model)
        self.assertEqual(demand["model_requests"],0)
        self.assertEqual(rows[0]["decision"]["action"],"E")
        no_model.assert_not_called()

    def test_auto_and_eager_preserve_actions(self):
        # Frozen guard measures the original experiment. Updated guard is a regression check.
        for rule, req in [(frozen_guard,31), (current_guard,21)]:
            for action in ROUTE:
                def predict(items, **_):
                    scores = np.zeros((len(items), len(ROUTE)))
                    scores[:, ROUTE.index(action)] = 6.
                    return scores
                auto, eager = copy.deepcopy(self.records), copy.deepcopy(self.records)
                a = dispatch(auto, self.lib, "auto", predict=predict, guard_fn=rule)
                b = dispatch(eager,self.lib,"eager",predict=predict,guard_fn=rule)
                self.assertEqual(a["unique_model_prompts"],req)
                self.assertEqual(b["unique_model_prompts"],136)
                self.assertEqual([r["decision"] for r in auto], [r["decision"] for r in eager])

    def test_archived_scores(self):
        # Only the winner and its confidence matter for guard decisions. Allocate residual
        # probability uniformly so no other class can replace the saved winner.
        path = ROOT / "reference/ablation/public_evidence.json"
        if not path.exists():
            self.skipTest("Optional archived ablation records not installed")
        frozen = load(path)["challenge"]
        by_text = {}
        for row, cached in zip(self.records, frozen, strict=True):
            key = prompt(row["query"], row["net"], row["text"], row["retrieval"]["note"])
            by_text[key] = cached
        def replay(items, **_):
            logits = []
            for s in items:
                q = by_text[s]
                p = q["confidence"]
                probs = np.full(len(ROUTE), max(1.e-14, 1.-p)/(len(ROUTE)-1))
                probs[ROUTE.index(q["label"])] = p
                logits.append(np.log(probs))
            return np.stack(logits)
        for rule, key in [(frozen_guard,"combined"),(current_guard,"regression")]:
            rows=copy.deepcopy(self.records)
            dispatch(rows,self.lib,"auto",predict=replay,guard_fn=rule)
            self.assertEqual([r["decision"]["action"] for r in rows], [c[key] for c in frozen])

    def test_reject_bad_outputs(self):
        with self.assertRaises(ValueError):
            dispatch(copy.deepcopy(self.records),self.lib,"eager",predict=lambda *a,**k: np.zeros((1,1)))
        with self.assertRaises(ValueError):
            dispatch([],self.lib,"invalid-policy")


if __name__ == "__main__":
    unittest.main()
