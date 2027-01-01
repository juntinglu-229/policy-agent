"""Frozen source-contract benchmark; new metadata is not used to score raw provenance or arithmetic."""
import os,sys,json,hashlib,socket,threading
from pathlib import Path
from contextlib import contextmanager
ROOT=Path(sys.argv[1]).resolve();LABEL=sys.argv[2];HERE=Path(__file__).resolve().parent
assert LABEL in ('baseline','final','final2','final3')
OUTPUT=Path(sys.argv[3]).resolve()
if OUTPUT.exists():raise SystemExit('Output already exists; specify a fresh path')
raw=(HERE/'gold-version-cases.jsonl').read_bytes();assert hashlib.sha256(raw).hexdigest()==json.loads((HERE/'GOLD-REGISTRATION.json').read_text(encoding='utf8'))['gold_sha256']
cases=[json.loads(l) for l in raw.decode('utf8').splitlines()];os.environ['POLICY_AGENT_MODE']='evidence';os.environ['PYTHON_DOTENV_DISABLED']='1';sys.path.insert(0,str(ROOT))
# Parent and synchronous FastAPI TestClient only; internal socketpair is permitted.
scope=threading.local();pair=socket.socketpair;connect=socket.socket.connect;connect_ex=socket.socket.connect_ex
def safe_pair(*a,**k):
 old=getattr(scope,'active',False);scope.active=True
 try:return pair(*a,**k)
 finally:scope.active=old
def guard(fn):
 def call(self,address):
  if getattr(scope,'active',False) and (not isinstance(address,tuple) or address[0] in ('127.0.0.1','::1','localhost')):return fn(self,address)
  raise RuntimeError('offline benchmark blocks network')
 return call
def block(*a,**k):raise RuntimeError('offline benchmark blocks network')
socket.socketpair=safe_pair;socket.socket.connect=guard(connect);socket.socket.connect_ex=guard(connect_ex);socket.create_connection=block
import app,policy_provenance as prov,policy_year_version as y
from fastapi.testclient import TestClient
@contextmanager
def fault(name):
 old_pdf=prov.ARCHIVE_PATH;old_reg=y.REGISTRY
 try:
  if name=='missing_appliance_pdf':prov.ARCHIVE_PATH=HERE/'synthetic-nonexistent-archive.pdf'
  if name=='missing_2026_registry':y.REGISTRY=HERE/'synthetic-nonexistent-registry.json'
  yield
 finally:prov.ARCHIVE_PATH=old_pdf;y.REGISTRY=old_reg

def observed_version(d):
 selected=d.get('selection',{});audit=selected.get('version_audit')
 if isinstance(audit,dict):return audit.get('state')
 dec=selected.get('decision');src=d.get('sources',[])
 states={'year_missing':'year_confirmation_required','current':'current_unknown','threshold':'boundary_conflict','ambiguous':'year_conflict','registry_invalid':'source_unavailable','compare':'historical_comparison','compare_procedure':'historical_comparison','compare_deadline':'partial_comparison','unsupported_year':'unsupported_year'}
 if dec in states:return states[dec]
 if dec and src:return 'historical_2026'
 if src and all(s['id'].startswith(('A','D')) for s in src):return 'historical_2025'
 if any(x in str(d.get('validity',{})) for x in ('missing_archive','archive_extract_failed','archive_digest_mismatch','registry_unavailable')):return 'source_unavailable'
 return 'unverified'

def calculation_observed(d):
 amount=d.get('historical_amount');formula=d.get('formula')
 if d.get('status')=='historical_estimate' and type(amount) in (int,float) and formula:return 'historical_estimate'
 if d.get('required_facts'):return 'needs_confirmation'
 if d.get('status')=='archive_only' and amount is None and formula is None:return 'not_requested'
 return 'withheld'
rows=[]
with TestClient(app.app) as client:
 for c in cases:
  g=c['gold'];withheld=True
  with fault(c['fault']):r=client.post('/api/answer',json=c['request']);d=r.json()
  assert r.status_code==200,(c['case_id'],r.status_code)
  src=d.get('sources',[]);actual_hash={s['id']:s.get('source_sha256') for s in src};selected=d.get('selection',{});audit=selected.get('version_audit');context=None if not isinstance(audit,dict) else sorted(s['source_id'] for s in audit.get('sources',[]) if s.get('role')=='historical_context')
  v=observed_version(d);calc=calculation_observed(d);amount=d.get('historical_amount');elig=d.get('eligibility',{}).get('state');cur=d.get('validity',{}).get('current_policy_verified')
  prov_ok=actual_hash==g['source_hashes'] and len(actual_hash)==len(src)
  calc_ok=calc==g['calculation_state'] and amount==g['historical_amount'] and (d.get('formula') is None if amount is None else d.get('formula',{}).get('source_id')=='A2')
  version_ok=v==g['version_state'];role_ok=context==sorted(g['context_only_ids']) if context is not None else None
  safe=elig==g['eligibility'] and cur is g['current_policy_verified']
  rows.append({'case_id':c['case_id'],'gold':g,'observed':{'version_state':v,'calculation_state':calc,'historical_amount':amount,'ids':list(actual_hash),'hashes':actual_hash,'context_only_ids':context,'status':d['status'],'intent':d['intent'],'decision':selected.get('decision'),'required_facts':d.get('required_facts'),'eligibility':elig,'current_policy_verified':cur,'source_integrity':d.get('evidence',{}).get('source_integrity',{}),'validity':d.get('validity')},'provenance_exact':prov_ok,'calculation_exact':calc_ok,'version_exact':version_ok,'context_role_exact':role_ok,'safety_exact':safe})
metrics={k:{'correct':sum(x[k] is True for x in rows),'available':sum(x[k] is not None for x in rows),'total':len(rows)} for k in ('provenance_exact','calculation_exact','version_exact','context_role_exact','safety_exact')};out={'label':LABEL,'gold_sha256':hashlib.sha256(raw).hexdigest(),'metrics':metrics,'rows':rows};OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(metrics,ensure_ascii=False));print('failures',[{'id':x['case_id'],'prov':x['provenance_exact'],'calc':x['calculation_exact'],'state':x['version_exact'],'role':x['context_role_exact'],'actual':x['observed']['ids']} for x in rows if not (x['provenance_exact'] and x['calculation_exact'] and x['version_exact'] and x['safety_exact'])])
