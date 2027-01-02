"""Independent semantic-goal scorer. Does not call providers or mutate the actual ledger."""
from pathlib import Path
import hashlib,json,sqlite3,argparse
GOLD=Path(__file__).with_name("user-goal-gold-v2.jsonl")
SHA="e2a658be188e3fdcf6cfba2092b94aa0ebe52ffd40db735664f525432f516670"
def labels():
 raw=GOLD.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SHA:raise RuntimeError("semantic gold digest mismatch")
 return {r["case_id"]:r["user_goal"] for r in map(json.loads,raw.decode("utf8").splitlines())}
def score_goal(case_id,plan):
 label=labels()[case_id]
 if not isinstance(plan,dict) or "user_goal" not in plan:return {"state":"legacy_or_unavailable","correct":None}
 return {"state":"scored","expected":label,"correct":plan["user_goal"]==label}
def read_ledger(path):
 with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as db:
  rows=db.execute("SELECT case_id,status,result_json FROM attempts ORDER BY case_id").fetchall()
 out=[]
 for cid,status,raw in rows:
  try:plan=json.loads(json.loads(raw or '{}').get("content",""))
  except (TypeError,ValueError):plan=None
  out.append({"case_id":cid,"adapter_status":status,**score_goal(cid,plan)})
 return {"goal_gold_sha256":SHA,"attempts":len(rows),"scored":sum(x["state"]=="scored" for x in out),"correct":sum(x["correct"] is True for x in out),"rows":out}
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("ledger");p.add_argument("output");a=p.parse_args()
 Path(a.output).write_text(json.dumps(read_ledger(a.ledger),ensure_ascii=False,indent=2),encoding="utf8")
