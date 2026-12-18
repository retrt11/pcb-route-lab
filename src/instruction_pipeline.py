"""Run instruction tuning and ablation sequentially on the same single GPU."""
from pipeline import stage,complete
from strata_run import WORK
def main():
    out=WORK/"results"/"instructions"
    if not complete("intent_training") or not complete("intent_valid"):
        stage("intent_capture","src/instruction_data.py","collect")
    if not (out/"lock.json").exists():
        stage("intent_train","src/intent_train.py","cuda")
    if not complete("intent_blind") or not complete("intent_fields"):
        stage("intent_capture_test","src/instruction_data.py","test")
    stage("intent_metrics","src/intent_eval.py")
    print("Instruction experiment complete.",flush=True)
if __name__=="__main__":main()
