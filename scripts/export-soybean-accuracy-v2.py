"""Export second-round retrospective evidence without promoting a live model."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
LABELS={"multiscale":"Multi-window boosting","regimes":"Regime experts",
        "reservoir":"Recurrent memory","stacking":"Temporal stacking",
        "meta_filter":"Meta-label filter","agreement":"Expert agreement"}


def row_summary(row):
    return {"model":row["model"],"label":LABELS[row["model"]],
            "threshold":row["threshold"],"validationAccuracy":row["validation_accuracy"],
            "accuracy":row["accuracy"],"n":row["n"],"wins":row["wins"],
            "coverage":row["coverage"],"interval95":row["block_ci95"],
            "netSharpe":row["sharpe"],"pairedVsBlend":row["paired_vs_blend"]}


def main():
    source=ROOT/"previsao/saidas/acuracia_soja_v2/resultado.json"
    result=json.loads(source.read_text())
    if result["live_promoted"]:raise ValueError("This exporter publishes research evidence only.")
    payload={"version":1,"phase":2,"target":.6,"targetObserved":result["target_60_met"],
        "prospectiveConfirmed":False,"livePromoted":False,
        "start":result["protocol"]["retrospective_comparison"][0],
        "end":result["protocol"]["retrospective_comparison"][1],
        "trials":result["trials"],"cumulativeTrials":result["cumulative_trials"],
        "selected":row_summary(result["selected_final"]) if result["selected_final"] else None,
        "models":[row_summary(row) for row in result["model_evidence"]],
        "sourceSha256":hashlib.sha256(source.read_bytes()).hexdigest()}
    target=ROOT/"public/soybean-accuracy-research-v2.json"
    target.write_text(json.dumps(payload,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    print(target)


if __name__=="__main__":main()
