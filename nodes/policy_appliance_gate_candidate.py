"""Historical appliance candidate wiring (independent proof; not production approved)."""
from nodes.policy_request_gate_candidate import execute_appliance_request
from nodes.policy_context_candidate import collect_appliance_context
from nodes.policy_purchase_date_candidate import parse_purchase_date
import math
from nodes.policy_amount_candidate import ALIASES,parse_amount,_MONEY

CONTROLLED={"clarification","historical_rule_unavailable"}
FIELD_NAMES={"product_category":"家电品类","energy_level":"能效或水效等级","purchase_date":"实际采购日期","purchase_amount":"采购金额"}

def is_controlled_result(result):
    return result.get("kind") in CONTROLLED or (result.get("policy_provenance") or {}).get("status")=="reviewed_historical_estimate"

def controlled_answer(result):
    if (result.get("policy_provenance") or {}).get("status")=="reviewed_historical_estimate":
        return str(result["calculation"])+"\n来源：济商务字〔2025〕5号，第3–4页。仅为归档算例，实际资格尚未核验。"
    if result.get("kind")=="clarification":
        names=[FIELD_NAMES.get(k,k) for k in result.get("missing_fields",[])]
        return "请先补充或确认："+"、".join(names)+"。信息明确后才能按保存的历史规则计算；这不是当前政策资格确认。"
    return "保存的历史规则不足以完成本次计算；未作当前政策或实际资格判断。"

def guarded_amount(params,question):
    """Supervisor correction: reject a conflicting explicit FC amount, never silently override it."""
    amount=parse_amount(params,question)
    if not isinstance(params,dict) or params.get("purchase_amount") is None or amount is None:
        return amount
    text=question if isinstance(question,str) else ""
    textual=set()
    for match in _MONEY.finditer(text):
        try:
            v=float((match.group(1) or match.group(2)).replace(",",""))
        except (TypeError,ValueError,OverflowError):
            return None
        if not math.isfinite(v) or v<0:
            return None
        textual.add(v)
    if textual and (len(textual)!=1 or amount not in textual):
        return None
    return amount

def historical_appliance(calc,params,question, *, public=False):
    if public:
        from policy_provenance import read_approved_snapshot, unavailable, public_appliance_estimate
        snap=read_approved_snapshot(calc)
        if not snap.ok:
            return unavailable(snap.code, snap.digest)
        original_calc=calc
        class PublicAdapter:
            rules=original_calc.rules
            def calculate_appliance_subsidy(self, *args, **kwargs):
                return public_appliance_estimate(original_calc,*args,**kwargs)
        calc=PublicAdapter()
    cats=set()
    for key in ('家电', '济南自主家电品类', '历史家电规则'):
        rule=calc.rules.get(key,{})
        cats.update(rule.get("categories",[]))
    out=execute_appliance_request(calc,params,question,ALIASES,sorted(cats),collect_appliance_context,parse_purchase_date,guarded_amount)
    if out["kind"]=="clarification":
        return out
    raw=out.get("calculator_result")
    if isinstance(raw,dict) and public and raw.get("kind")=="historical_rule_unavailable":
        return {**raw,"context":out["context"]}
    if not isinstance(raw,dict) or raw.get("subsidy") is None:
        missing=raw.get("missing_fields",[]) if isinstance(raw,dict) else []
        return {"kind":"clarification" if missing else "historical_rule_unavailable","subsidy":None,"missing_fields":missing,"context":out["context"]}
    if public and (raw.get("policy_provenance") or {}).get("status")=="reviewed_historical_estimate":
        return {**raw,"context":out["context"]}
    return {**raw,"kind":"historical_rule_result","context":out["context"],
            "calculation":"仅按本地保存的历史规则快照，不代表当前政策或资格。"+str(raw.get("calculation",""))}
