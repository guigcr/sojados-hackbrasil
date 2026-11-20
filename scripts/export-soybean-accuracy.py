"""Publish only measured research evidence, never a replacement live signal."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
LABELS={"logistic_market":"Market logistic", "logistic_curve":"Curve + cross-market logistic",
        "boosted_curve":"Boosted classifier", "extra_trees":"Extra Trees",
        "q_bandit":"Contextual Q-bandit", "ensemble":"Model ensemble"}


def main():
    source=ROOT/"previsao/saidas/acuracia_soja/resultado.json"
    data=json.loads(source.read_text())
    chosen=data["selected_final"]
    selected={"label":LABELS[chosen["model"]],"model":chosen["model"],
              "accuracy":chosen["accuracy"],"n":chosen["n"],"wins":chosen["wins"],
              "coverage":chosen["coverage"],"validationAccuracy":data["selection"]["accuracy"],
              "interval95":data["selected_block_accuracy_ci95"]} if chosen else None
    rows=[]
    for row in data["final_comparison"]:
        if row["threshold"]!=.5:continue
        validation=next(v for v in data["validation"] if v["model"]==row["model"] and v["threshold"]==.5)
        evidence=next((v for v in data.get("model_evidence",[]) if v["model"]==row["model"] and v["threshold"]==.5),{})
        rows.append({"label":LABELS[row["model"]],"model":row["model"],
                     "validationAccuracy":validation["accuracy"],"accuracy":row["accuracy"],
                     "n":row["n"],"coverage":row["coverage"],"netSharpe":row["sharpe"],
                     "interval95":evidence.get("block_accuracy_ci95"),
                     "pairedVsBlend":evidence.get("paired_vs_existing_blend")})
    export={"version":1,"target":.6,"targetMet":data["target_60_met"],
            "livePromoted":data["live_promoted"],"status":data["status"],
            "start":data["protocol"]["final_comparison"][0],"end":data["protocol"]["final_comparison"][1],
            "trials":data["trials"],"selected":selected,"models":rows,
            "sourceSha256":hashlib.sha256(source.read_bytes()).hexdigest(),
            "paperScope":"Optimal order execution; not a demonstrated soybean direction predictor.",
            "qAdaptation":"Full-information terminal Q-bandit; not a reproduction of the paper's DQN or execution environment."}
    path=ROOT/"public/soybean-accuracy-research.json"
    path.write_text(json.dumps(export,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    print(path)


if __name__=="__main__":main()
