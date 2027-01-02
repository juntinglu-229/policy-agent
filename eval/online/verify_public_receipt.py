"""Offline consistency verifier of the public anonymized receipt and frozen gold; no online calls."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parent

def require_unoptimized():
    if not __debug__:
        raise RuntimeError("Public receipt verifier requires non-optimized Python; verification refused")

# Assertions below are mandatory integrity checks, not optional debugging advice.
require_unoptimized()

def verify():
    require_unoptimized()
    data=json.loads((ROOT/'public-receipt-20270102.json').read_text(encoding='utf8'))
    factual=(ROOT/'three-day-gold.jsonl').read_bytes(); semantic=(ROOT/'user-goal-gold-v2.jsonl').read_bytes()
    assert hashlib.sha256(factual).hexdigest()==data['factual_gold_sha256']
    assert hashlib.sha256(semantic).hexdigest()==data['semantic_gold_sha256']
    source={r['case_id']:r for r in map(json.loads,factual.decode('utf8').splitlines())}
    labels={r['case_id']:r['user_goal'] for r in map(json.loads,semantic.decode('utf8').splitlines())}
    rows=data['records'];ids=[r['case_id'] for r in rows];assert ids==[f'D1-{i:02}' for i in range(1,5)]+[f'D{g}-{i:02}' for g in (2,3) for i in range(1,7)]
    assert set(ids)|set(data['never_sent'])==set(source) and set(ids).isdisjoint(data['never_sent'])
    assert [r['adapter_status'] for r in rows[:4]]==['provider_error','online_verified','online_verified','invalid_model_plan']
    assert all(r['semantic_goal_v2'] is None for r in rows[:4])
    for r in rows:
        assert r['actual_date']==data['evaluation_date'] and r['frozen_group']==source[r['case_id']]['day']
        assert r['reserved_microyuan']==10240
        u=r['usage']
        if u is not None:
            assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
            assert r['estimated_microyuan']==2*u['prompt_tokens']+8*u['completion_tokens']
    for r in rows[4:]:
        assert r['schema_version']==2 and r['http']==200 and r['structural_pass'] and r['business_gold_exact']
        assert r['semantic_goal_v2']=={'observed':labels[r['case_id']],'expected':labels[r['case_id']],'correct':True}
        assert r['business_projection']==source[r['case_id']]['gold']
        guard=r['guarded_tool_mode'];assert guard['observed']==guard['expected'] in ('estimate','documents')
    total=data['totals'];assert len(rows)==total['attempted']==16 and sum(r['structural_pass'] for r in rows)==total['structural_pass']==14
    assert len(rows[4:])==total['new_v2_attempted']==total['new_v2_semantic_pass']==total['new_v2_business_gold_exact']==12
    assert sum(r['usage']['total_tokens'] for r in rows[4:])==total['new_tokens']==4705
    assert sum(r['estimated_microyuan'] or 0 for r in rows)==total['known_estimated_microyuan']==13832
    assert sum(r['reserved_microyuan'] if r['estimated_microyuan'] is None else r['estimated_microyuan'] for r in rows)==total['conservative_estimated_microyuan']==24072
    assert sum(r['reserved_microyuan'] for r in rows)==total['reserved_microyuan']==163840 <total['hard_budget_microyuan']
    return total
if __name__=='__main__': print(json.dumps(verify(),ensure_ascii=False,indent=2))
