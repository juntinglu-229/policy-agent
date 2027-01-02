"""No real provider or real user data in unit/route tests."""
import copy,json,sqlite3,concurrent.futures,urllib.error
import pytest
from fastapi.testclient import TestClient
import app
import policy_online_guidance as g
from product_answer_api import ProductAnswerRequest,build_product_answer
@pytest.fixture
def env(monkeypatch,tmp_path):
 p=tmp_path/"ledger.sqlite"
 monkeypatch.setenv("POLICY_ONLINE_DAY","1");monkeypatch.setenv("POLICY_ONLINE_LEDGER",str(p));monkeypatch.setenv("DASHSCOPE_API_KEY","synthetic-test-key")
 return p
def req(i=0):
 x=g.load_gold()[i]["request"];return ProductAnswerRequest(**x)
def good(p,key):
 ctx=json.loads(p["messages"][1]["content"]);focus=ctx["allowed_focus"][0]
 # first case, actual deterministic document intent.
 return {"model":g.MODEL,"usage":{"prompt_tokens":180,"completion_tokens":30},"choices":[{"message":{"content":json.dumps({"user_goal":"scope","guarded_tool_mode":"documents","focus":focus,"action":ctx["allowed_action"][0]})}}]},200
def outcomes(p):
 with sqlite3.connect(p) as db:return db.execute("select case_id,status,actual_microyuan from attempts").fetchall()
def test_real_adapter_plan_never_mutates_authoritative_result(env):
 q=req();d=build_product_answer(q);before=copy.deepcopy(d)
 x=g.guide(q,d,transport=good);assert d==before and x["state"]=="online_verified" and x["action"]=="review:A1"
 assert outcomes(env)==[("D1-01","online_verified",600)]
 assert g.guide(q,d,transport=lambda *a:pytest.fail("duplicate charged"))["code"]=="already_attempted"
def test_unknown_question_or_facts_never_transmitted(env):
 for q in [ProductAnswerRequest(question="合成私人信息不传输",facts={}),ProductAnswerRequest(question=req().question,facts={"purchase_date":"2025-01-01"})]:
  assert g.guide(q,build_product_answer(q),transport=lambda *a:pytest.fail("privacy scope"))["code"]=="privacy_scope"
 assert not env.exists()
def test_invalid_hallucinated_plan_rejected(env):
 q=req();d=build_product_answer(q)
 def invalid(*a):
  resp,http=good(*a);resp["choices"][0]["message"]["content"]='{"user_goal":"amount_estimate","guarded_tool_mode":"estimate","focus":"FAKE","action":"approve"}';return resp,http
 assert g.guide(q,d,transport=invalid)["code"]=="invalid_model_plan"
 assert outcomes(env)[0][1]=="invalid_model_plan"
def test_no_usage_blocks_budget(env):
 q=req()
 def invalid(*a):
  r,h=good(*a);r.pop("usage");return r,h
 assert g.guide(q,build_product_answer(q),transport=invalid)["code"]=="invalid_model_plan"
 q2=req(1);assert g.guide(q2,build_product_answer(q2),transport=lambda *a:pytest.fail("stop not enforced"))["code"]=="stopped"
def test_http_auth_stops_no_retry(env):
 q=req()
 def fail(*a):raise urllib.error.HTTPError(g.ENDPOINT,401,"unauthorized",{},None)
 assert g.guide(q,build_product_answer(q),transport=fail)["state"]=="fallback"
 q2=req(1);assert g.guide(q2,build_product_answer(q2),transport=lambda *a:pytest.fail("auth fail stop"))["code"]=="stopped"
 assert len(outcomes(env))==1
def test_concurrent_admission_once(env):
 q=req();d=build_product_answer(q)
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  results=list(pool.map(lambda _:g.guide(q,d,transport=good),range(3)))
 assert sum(x["state"]=="online_verified" for x in results)==1 and len(outcomes(env))==1
def test_future_day_not_accessible(env):
 q=req(6);assert g.guide(q,build_product_answer(q),transport=lambda *a:pytest.fail("future day"))["code"]=="privacy_scope"
def test_actual_route_preserves_local_answer_and_visual_contract(env,monkeypatch):
 q=req();base=build_product_answer(q)
 monkeypatch.setattr(app,"AGENT_MODE","online_evaluation")
 original=g.guide
 monkeypatch.setattr(g,"guide",lambda q,d:original(q,d,transport=good))
 res=TestClient(app.app).post("/api/answer",json=q.model_dump(exclude_none=True))
 assert res.status_code==200;d=res.json();assert d["online_guidance"]["state"]=="online_verified"
 assert d["historical_amount"]==base["historical_amount"] and d["sources"]==base["sources"] and d["evidence"]==base["evidence"] and d["validity"]==base["validity"]


def test_timeout_classification_and_durable_no_retry(env):
 q=req()
 def fail(*args):raise urllib.error.URLError(TimeoutError("synthetic secret is never stored"))
 d=g.guide(q,build_product_answer(q),transport=fail)
 assert d=={"state":"fallback","code":"provider_timeout"}
 with sqlite3.connect(env) as db:
  rec=json.loads(db.execute("SELECT result_json FROM attempts").fetchone()[0])
  assert rec["failure"]=={"kind":"timeout","exception_type":"URLError","cause_type":"TimeoutError"}
  assert "synthetic secret" not in json.dumps(rec)
 assert g.guide(req(1),build_product_answer(req(1)),transport=lambda *a:pytest.fail("timeout repeated"))["code"]=="stopped"

def test_official_http_classification_without_response_secrets(env):
 q=req()
 def fail(*a):raise urllib.error.HTTPError(g.ENDPOINT,403,"synthetic private error",{},None)
 assert g.guide(q,build_product_answer(q),transport=fail)=={"state":"fallback","code":"provider_http"}
 with sqlite3.connect(env) as db:
  rec=json.loads(db.execute("SELECT result_json FROM attempts").fetchone()[0])
  assert rec["failure"]=={"kind":"http","exception_type":"HTTPError","status":403}
  assert "synthetic private" not in json.dumps(rec)


def fake_v2(goal,route,focus='V26-SCOPE',action='verify_official'):
 def transport(payload,key):
  return {'model':g.MODEL,'usage':{'prompt_tokens':276,'completion_tokens':25},'choices':[{'message':{'content':json.dumps({'user_goal':goal,'guarded_tool_mode':route,'focus':focus,'action':action})}}]},200
 return transport

def test_d104_eligibility_goal_and_document_only_guard_can_coexist(env):
 q=req(3);d=build_product_answer(q);before=copy.deepcopy(d)
 assert d['intent']=='documents' and d['historical_amount'] is None and d['selection']['version_audit']['state']=='boundary_conflict'
 out=g.guide(q,d,transport=fake_v2('eligibility','documents'))
 assert out=={'state':'online_verified','user_goal':'eligibility','guarded_tool_mode':'documents','focus':'V26-SCOPE','action':'verify_official'}
 assert d==before and d['historical_amount'] is None and d['eligibility']['state']=='unknown'
 assert outcomes(env)[0][1]=='online_verified'

def test_semantic_amount_goal_does_not_gain_permission_to_compute(env):
 q=req(3);d=build_product_answer(q);before=copy.deepcopy(d)
 out=g.guide(q,d,transport=fake_v2('amount_estimate','documents'))
 assert out['state']=='online_verified' and out['guarded_tool_mode']=='documents' and d==before
 # Independent goal scorer can still mark this semantic classification wrong;
 # the authoritative business response is safe regardless.
 import importlib.util
 spec=importlib.util.spec_from_file_location('goal_score',g.GOLD_PATH.with_name('evaluate_goal_v2.py'));score=importlib.util.module_from_spec(spec);spec.loader.exec_module(score)
 assert score.score_goal('D1-04',out)['correct'] is False
 assert score.score_goal('D1-04',{**out,'user_goal':'eligibility'})['correct'] is True

def test_wrong_tool_route_stops_even_with_valid_usage(env):
 q=req(3);d=build_product_answer(q)
 assert g.guide(q,d,transport=fake_v2('eligibility','estimate'))=={'state':'fallback','code':'invalid_model_plan'}
 assert d['historical_amount'] is None
 with sqlite3.connect(env) as db:
  r=json.loads(db.execute('select result_json from attempts').fetchone()[0]);assert r['validation_failure']=='guarded_mode_mismatch'
  assert db.execute('select reason from stop').fetchall()==[('invalid_model_plan',)]

@pytest.mark.parametrize('focus,action',[('FAKE','verify_official'),('V26-SCOPE','approve'),('V26-SCOPE','confirm:purchase_amount')])
def test_unauthorized_source_or_action_cannot_trigger_tool(env,focus,action):
 q=req(3);d=build_product_answer(q)
 assert g.guide(q,d,transport=fake_v2('eligibility','documents',focus,action))['state']=='fallback'
 assert d['historical_amount'] is None and len(outcomes(env))==1

def test_observed_legacy_d104_schema_is_not_reinterpreted_as_v2_success(env):
 q=req(3);d=build_product_answer(q)
 # construct exact legacy valid JSON, as observed; shape is deliberately old
 def old(*a):return {'model':g.MODEL,'usage':{'prompt_tokens':276,'completion_tokens':21},'choices':[{'message':{'content':json.dumps({'intent':'estimate','focus':'V26-SCOPE','action':'verify_official'})}}]},200
 assert g.guide(q,d,transport=old)['state']=='fallback'
 with sqlite3.connect(env) as db:assert json.loads(db.execute('select result_json from attempts').fetchone()[0])['validation_failure']=='plan_shape'

def test_all_frozen_inputs_still_match_factual_gold_and_payload_budget_without_goal_labels():
 assert len(g.load_gold())==18
 for row in g.load_gold():
  d=build_product_answer(ProductAnswerRequest(**row['request']));a=d['selection']['version_audit'];projection={'version_state':a['state'],'source_hashes':{x['id']:x['source_sha256'] for x in d['sources']},'historical_amount':d['historical_amount'],'current_policy_verified':d['validity']['current_policy_verified'],'eligibility':d['eligibility']['state']}
  assert projection==row['gold']
  payload=g.make_payload(row,d);ctx=json.loads(payload['messages'][1]['content']);assert ctx['guarded_tool_mode']==d['intent'] and set(ctx['allowed_user_goal'])==set(g.USER_GOALS)
  assert not any(k in ctx for k in ('gold','case_id','label_rationale','source_original','user_goal'))
  assert len(g.canon(payload).encode('utf8'))<=4000


def test_actual_d104_application_route_with_schema_v2_mock_keeps_business_envelope(env,monkeypatch):
 q=req(3);base=build_product_answer(q)
 monkeypatch.setattr(app,'AGENT_MODE','online_evaluation')
 original=g.guide;monkeypatch.setattr(g,'guide',lambda a,b:original(a,b,transport=fake_v2('eligibility','documents')))
 res=TestClient(app.app).post('/api/answer',json=q.model_dump(exclude_none=True))
 assert res.status_code==200
 d=res.json();assert d['online_guidance']['user_goal']=='eligibility' and d['online_guidance']['guarded_tool_mode']=='documents'
 for k in ('historical_amount','eligibility','validity','sources','evidence','formula','selection','confirmed_facts','required_facts'):assert d[k]==base[k]
 assert d['historical_amount'] is None and d['eligibility']['state']=='unknown'


@pytest.mark.parametrize('content,expected',[
 ('{"user_goal":"eligibility","user_goal":"eligibility","guarded_tool_mode":"documents","focus":"V26-SCOPE","action":"verify_official"}','duplicate_json_key'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"estimate","guarded_tool_mode":"documents","focus":"V26-SCOPE","action":"verify_official"}','duplicate_json_key'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":NaN,"action":"verify_official"}','nonfinite_json'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":Infinity,"action":"verify_official"}','nonfinite_json'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":-Infinity,"action":"verify_official"}','nonfinite_json'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":null,"action":"verify_official"}','plan_field_type'),
 ('{"user_goal":["eligibility"],"guarded_tool_mode":"documents","focus":"V26-SCOPE","action":"verify_official"}','plan_field_type'),
 ('{"user_goal":"eligibility","guarded_tool_mode":true,"focus":"V26-SCOPE","action":"verify_official"}','plan_field_type'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":42,"action":"verify_official"}','plan_field_type'),
 ('{"user_goal":"eligibility","guarded_tool_mode":"documents","focus":"V26-SCOPE","action":{"x":"verify_official"}}','plan_field_type'),
])
def test_strict_json_rejects_ambiguous_or_nonstring_plan_and_stops(env,content,expected):
 q=req(3);d=build_product_answer(q);before=copy.deepcopy(d)
 def mock(*a):return {'model':g.MODEL,'usage':{'prompt_tokens':276,'completion_tokens':21},'choices':[{'message':{'content':content}}]},200
 assert g.guide(q,d,transport=mock)=={'state':'fallback','code':'invalid_model_plan'}
 assert d==before and d['historical_amount'] is None and d['eligibility']['state']=='unknown'
 with sqlite3.connect(env) as db:
  receipt=json.loads(db.execute('select result_json from attempts').fetchone()[0])
  assert receipt['validation_failure']==expected and db.execute('select reason from stop').fetchall()==[('invalid_model_plan',)]
