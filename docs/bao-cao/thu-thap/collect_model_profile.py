from pathlib import Path
import json
import platform
from datetime import datetime, timezone
import pandas as pd
from xgboost import XGBRegressor

root=Path(__file__).resolve().parents[3]
out=root/"docs/bao-cao/so-lieu"
model_path=root/"data/models/causal_eta_v3/model.json"
manifest=json.loads(model_path.with_name("manifest.json").read_text())
data=json.loads(model_path.read_text())
learner=data["learner"]
trees=learner["gradient_booster"]["model"]["trees"]
depths=[]
for tree in trees:
    stack=[(0,0)]
    maximum=0
    while stack:
        idx,depth=stack.pop()
        maximum=max(maximum,depth)
        for child in (tree["left_children"][idx],tree["right_children"][idx]):
            if child>=0:
                stack.append((child,depth+1))
    depths.append(maximum)
model=XGBRegressor()
model.load_model(model_path)
booster=model.get_booster()
counts=booster.get_score(importance_type="weight")
gains=booster.get_score(importance_type="gain")
pd.DataFrame([dict(feature=f,splits=counts.get(f,0),mean_gain=gains.get(f,0)) for f in manifest["features"]]).sort_values("mean_gain",ascending=False).to_csv(out/"model-importance.csv",index=False)
(out/"model-profile.json").write_text(json.dumps(dict(model_sha256=manifest["hashes"]["model"],file_bytes=model_path.stat().st_size,
    read_at=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    serialized_xgboost_version=data["version"],objective=learner["objective"]["name"],
    observed_max_depth=max(depths),trees=len(trees),total_nodes=sum(len(t["left_children"]) for t in trees),
    features=len(manifest["features"]),best_iteration=manifest["best_iteration"],
    no_valid=manifest["provenance"]["no_valid"],early_stopped_on_test=manifest["early_stopped_on_test"]),indent=2))
