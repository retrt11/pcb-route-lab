"""Re-run the public KiCad demonstration on private copies only, without model weights."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from paths import WORK
from kicad import check_drc
from pcb_edit import sha, clone
from repair import examine, prepare_scores, apply
from repair_plan import hashes


def verify():
    data = WORK / "data/repair/own_test_003"
    recorded = WORK / "results/repair_bench/own_test_003"
    audit = json.loads((recorded / "report.json").read_text(encoding="utf8"))
    src = data / "base.kicad_pcb"
    after = recorded / "corrected" / src.name
    initial, model_result = hashes(src), hashes(after)
    if initial != audit["source_sha256"] or sha(after) != audit["output_hash"]:
        raise RuntimeError("Demo file checksum mismatch")
    with TemporaryDirectory(prefix="route_lab_") as folder:
        temp = Path(folder)
        rec = examine(src, temp / "rules")
        before = rec["before"]
        print("KiCad", before["version"], "input", before["error_types"])
        if before["errors"] != 4 or before["error_types"].get("shorting_items") != 2:
            raise RuntimeError("Unexpected input diagnostics. See the KiCad version in docs/SETUP.md")
        frozen = check_drc(clone(after, temp / "reference" / after.name))
        if any(frozen[k] for k in ("errors","warnings","unconnected")):
            raise RuntimeError(f"Unexpected reference result: {frozen}")
        print("Recorded model-ranked output passed a fresh DRC. No inference was run.")
        prepare_scores([rec], backend="rules")
        trial = apply(rec)
        if trial["status"] != "corrected" or not trial["input_unchanged"]:
            raise RuntimeError("Could not verify the geometric correction")
        if any(trial["after"][k] for k in ("errors", "warnings", "unconnected")):
            raise RuntimeError("A residual issue was detected")
        for result, name in ((audit,"recorded model"),(trial,"fresh rules")):
            extra = sum(op["extra_mm"] for op in result["chosen"])
            print(f"{name}: errors={result['after']['errors']}, added length={extra:.5f} mm")
        protected = examine(src, temp/"protect", protect=["SIG4","SIG5"])
        if protected["edits"]:
            raise RuntimeError("Protected traces are being modified")
        if (initial,model_result) != (hashes(src),hashes(after)):
            raise RuntimeError("A source file changed")
        print("Original and reference hashes unchanged. Net protection passed.")


if __name__ == "__main__":
    verify()
