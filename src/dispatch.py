"""Resolve an explicit instruction before tokenization. Unresolved requests share one model batch."""
from __future__ import annotations

from typing import Callable
from collections.abc import Sequence
import numpy as np

from guard import guarded
from instruction import prompt, MEANING, POLICY
from policy_router import ROUTE

MODES = ("auto", "eager", "rules")

def model_batch(texts: Sequence[str], reserve=None, force=False) -> np.ndarray:
    """Only this path needs Strata, tokenizer files or a checkpoint."""
    from strata_run import encode
    from local_predict import run_seqs
    from policy_router import router_logits
    ids = [encode(s) for s in texts]
    return router_logits(run_seqs(ids, reserve=reserve, force=force))


def dispatch(rows, lib, mode="auto", *, reserve=None, force=False,
             predict: Callable = model_batch, guard_fn: Callable = guarded):
    """Annotate rows in original order, returning pre-cache model demand statistics.

    auto   computes the same actions as eager when hard stop and hint results are
           independent of neural predictions. The project lookup is always retained.
    eager  captures a model score for every row, including explicit overrides.
    rules  abstains if neither the explicit instruction nor a hard stop applies.
    """
    if mode not in MODES:
        raise ValueError(f"Unknown dispatch policy {mode!r}")
    todo = {}
    for i, row in enumerate(rows):
        verdict = guard_fn(row["text"], "E", 0., lib, row["retrieval"], rules_only=True)
        if mode == "eager" or (mode == "auto" and verdict["source"] == "unrecognized"):
            s = prompt(row["query"], row["net"], row["text"], row["retrieval"]["note"])
            todo.setdefault(s, []).append(i)
        else:
            row.update(decision=verdict, raw=None, score=None, model_requested=False)

    if todo:
        scores = np.asarray(predict(list(todo), reserve=reserve, force=force))
        if scores.shape != (len(todo), len(ROUTE)) or not np.all(np.isfinite(scores)):
            raise ValueError("Expected one finite logit per action for each request")
        for indices, logits in zip(todo.values(), scores, strict=True):
            label = ROUTE[int(logits.argmax())]
            probs = np.exp(logits - logits.max())
            confidence = float(probs.max() / probs.sum())
            for i in indices:
                row = rows[i]
                verdict = guard_fn(row["text"], label, confidence, lib, row["retrieval"])
                row.update(decision=verdict, raw=label, score=round(confidence, 5), model_requested=True)

    for row in rows:
        row["preference"] = MEANING[POLICY.index(row["decision"]["action"])]
    volume = sum(map(len, todo.values()))
    return {"dispatch": mode, "requests": len(rows), "model_requests": volume,
            "unique_model_prompts": len(todo), "skipped_before_tokenization": len(rows) - volume}
