"""Real Edge product workflow. Faults are explicitly synthetic except owned service stop/restart."""
import argparse,json,time,sys,os,re,socket,subprocess,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
if not __debug__:raise SystemExit('This acceptance runner requires assertions enabled.')
if sys.platform!='win32':raise SystemExit('The owned-listener proof requires Windows netstat.')
cli=argparse.ArgumentParser(description='Local-only delivery test: creates, owns, restarts and stops only its own isolated backend process.')
cli.add_argument('--port',type=int,required=True,help='An unused localhost port; never use a running product port.')
cli.add_argument('--output',type=Path,required=True,help='New directory for local synthetic screenshots/logs; not committed.')
cli.add_argument('--edge',type=Path,default=Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Microsoft'/'Edge'/'Application'/'msedge.exe')
args=cli.parse_args()
if not 1024<=args.port<=65535:raise SystemExit('Choose an unused non-privileged port.')
PROJECT=Path(__file__).resolve().parents[1]
if not (PROJECT/'intelli-policy'/'dist'/'index.html').is_file():raise SystemExit('Build the UI first using the README commands.')
if not args.edge.is_file():raise SystemExit('Microsoft Edge executable not found; provide --edge.')
ROOT=args.output.resolve()
if ROOT.exists():raise SystemExit('Choose a new output directory.')
ROOT.mkdir(parents=True)
PORT=args.port
BASE=f'http://127.0.0.1:{PORT}';EDGE=str(args.edge.resolve())
OUT=ROOT/'delivery-ui';OUT.mkdir()
checks=[];errors=[];external=[];calls=[];fault=[None];screens=[];real_restart={};owned=[]
def mark(name,kind='actual local product'):
 checks.append({'name':name,'kind':kind})
def setup(page):
 def route(r):
  url=r.request.url
  if not url.startswith(BASE+'/'):external.append(url);r.abort();return
  if url==BASE+'/api/answer' and r.request.method=='POST' and fault[0]:
   item=fault.pop();fault.append(None)
   if item=='503':r.fulfill(status=503,content_type='application/json',body='{"detail":"synthetic server failure"}');return
   if item=='malformed':r.fulfill(status=200,content_type='application/json',body='{');return
   if item=='schema':r.fulfill(status=200,content_type='application/json',body='{"status":"synthetic_invalid"}');return
   if item=='network':r.abort('connectionrefused');return
  r.continue_()
 page.route('**/*',route);page.on('pageerror',lambda e:errors.append(str(e)))
 page.on('request',lambda r:calls.append(r.post_data_json) if r.url==BASE+'/api/answer' and r.method=='POST' else None)
def enter(p):
 p.goto(BASE+'/',wait_until='networkidle')
 if p.get_by_role('button',name='进入系统',exact=True).is_visible():p.get_by_role('button',name='进入系统',exact=True).click()
 p.get_by_role('heading',name='你想办理什么？').wait_for()
def new(p):p.get_by_role('button',name='＋ 新建咨询').click()
def select(p,year):p.get_by_label('咨询政策年份').select_option(year)
def ask(p,q):
 p.get_by_label('你想咨询的问题').fill(q)
 with p.expect_response(lambda r:r.url==BASE+'/api/answer' and r.request.method=='POST') as answer:p.get_by_role('button',name='开始咨询',exact=True).click()
 d=answer.value.json();p.locator('#consultation-result').wait_for();return d
def shot(p,name,target=None):
 if target:p.locator(target).scroll_into_view_if_needed()
 p.wait_for_timeout(150);p.screenshot(path=str(OUT/name),animations='disabled');screens.append(name)
def wait_error(p,text,q,year=None):
 p.get_by_role('alert').get_by_text(text,exact=False).wait_for()
 assert p.get_by_label('你想咨询的问题').input_value()==q
 if year is not None:assert p.get_by_label('咨询政策年份').input_value()==year
 assert p.locator('#consultation-result').count()==0
 assert p.get_by_role('button',name='重试本轮咨询').is_visible()
def retry(p):
 with p.expect_response(lambda r:r.url==BASE+'/api/answer' and r.request.method=='POST') as ans:p.get_by_role('button',name='重试本轮咨询').click()
 d=ans.value.json();p.locator('#consultation-result').wait_for();return d
def delay_one(p,ms):
 # Browser-only fault: real endpoint responds, then this one call holds its response despite abort.
 p.evaluate("""ms=>{const old=window.fetch;window.fetch=(url,options)=>{if(String(url).endsWith('/api/answer')){window.fetch=old;const opts={...options};delete opts.signal;return old(url,opts).then(r=>new Promise(resolve=>setTimeout(()=>resolve(r),ms)))}return old(url,options)}}""",ms)
def submit_without_wait(p,q):
 p.get_by_label('你想咨询的问题').fill(q);p.get_by_role('button',name='开始咨询',exact=True).click()
def netstat_pid():
 raw=subprocess.check_output(['netstat','-ano','-p','tcp'],text=True,encoding='gbk',errors='replace')
 matches=re.findall(rf'^\s*TCP\s+127\.0\.0\.1:{PORT}\s+0\.0\.0\.0:0\s+\S+\s+(\d+)\s*$',raw,re.M)
 return int(matches[0]) if len(matches)==1 else None
def health():
 with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BASE+'/api/health',timeout=2) as r:return json.load(r)
def assert_offline(h):assert h['mode']=='offline_evidence' and not h['agent_ready'] and not h['kb_ready']
def stop_owned(proc):
 if proc not in owned:raise RuntimeError('Refusing to stop any process not launched by this runner.')
 if proc.poll() is None:
  proc.terminate()
  try:proc.wait(timeout=8)
  except subprocess.TimeoutExpired:
   proc.kill();proc.wait(timeout=8)
def start_owned():
 # Check both binding and actual listener before creating a new owned child.
 if netstat_pid() is not None:raise RuntimeError('Selected port is already occupied; no existing process will be stopped.')
 with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
  probe.bind(('127.0.0.1',PORT))
 env=dict(os.environ)
 for key in list(env):
  if re.search(r'(?:api[_-]?key|access[_-]?token|credential|authorization|password|secret)',key,re.I):env.pop(key,None)
 env.update(POLICY_AGENT_MODE='evidence',PYTHON_DOTENV_DISABLED='1',PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
 tag=f'owned-{len(owned)+1}'
 with (ROOT/f'{tag}.stdout.log').open('xb') as stdout,(ROOT/f'{tag}.stderr.log').open('xb') as stderr:
  proc=subprocess.Popen([sys.executable,'-B','-u','-m','uvicorn','app:app','--host','127.0.0.1','--port',str(PORT)],cwd=PROJECT,env=env,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
 owned.append(proc)
 try:
  for _ in range(60):
   if proc.poll() is not None:break
   if netstat_pid()==proc.pid:
    try:
     h=health();assert_offline(h);return proc,h
    except Exception:pass
   time.sleep(.25)
  raise RuntimeError('Owned offline server did not become healthy.')
 except BaseException:
  stop_owned(proc);raise
def actual_restart(p,proc):
 if proc not in owned or proc.poll() is not None or netstat_pid()!=proc.pid:raise RuntimeError('Not the runner-owned listener; refusing restart.')
 assert_offline(health())
 pid=proc.pid
 stop_owned(proc)
 for _ in range(30):
  if netstat_pid() is None:break
  time.sleep(.2)
 if netstat_pid() is not None:raise RuntimeError('A listener remains; refusing restart.')
 q='2026年手机办理流程？';submit_without_wait(p,q);wait_error(p,'暂时无法连接本机',q)
 shot(p,'12-actual-service-down.png','.ev-error')
 new,h=start_owned()
 d=retry(p);assert d['historical_amount'] is None and d['sources']
 real_restart.update({'old_pid':pid,'new_pid':new.pid,'old_process_terminated':True,'verified_new_listener':netstat_pid()==new.pid,'health':h})
 shot(p,'13-actual-service-recovered.png','#consultation-result')
 mark('actual owned local process stopped, visible failure, restarted and exact retry','actual local process stop/restart')
try:
 initial,initial_health=start_owned()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=EDGE)
  p=browser.new_page(viewport={'width':1440,'height':900});setup(p);enter(p)
  guide=p.get_by_label('首次咨询操作指引');assert guide.is_visible()
  if guide.evaluate('(e)=>e.tagName==="DETAILS"&&!e.open'):guide.locator('summary').click()
  assert '只补必要信息' in guide.inner_text() and '查看办理下一步' in guide.inner_text()
  p.get_by_label('咨询政策年份').focus();p.get_by_label('咨询政策年份').press('Home');p.get_by_label('咨询政策年份').press('ArrowDown');assert p.get_by_label('咨询政策年份').input_value()=='2025'
  shot(p,'01-first-guide.png');mark('first guide, native year selector keyboard and historical limits')
  q='买了冰箱，1级能效，优惠后成交价5000元，能领多少？'
  p.get_by_label('你想咨询的问题').fill(q)
  with p.expect_response(lambda r:r.url==BASE+'/api/answer' and r.request.method=='POST') as ans:p.get_by_label('你想咨询的问题').press('Enter')
  d=ans.value.json();assert calls[-1]['question'].startswith('2025年：') and calls[-1]['facts']=={} and d['historical_amount'] is None
  p.locator('#purchase-confirmation').wait_for()
  p.get_by_label('产品品类',exact=True).fill('电冰箱');p.get_by_label('实际购买日期',exact=True).fill('2025-02-01');p.get_by_label('能效等级',exact=True).select_option('1级能效');p.get_by_label('优惠后成交价（元）',exact=True).fill('5000');p.get_by_label('我确认填写的是实际购买信息').check()
  with p.expect_response(lambda r:r.url==BASE+'/api/answer' and r.request.method=='POST') as ans:p.get_by_role('button',name='提交已确认的信息').click()
  d=ans.value.json();assert d['historical_amount']==1000 and calls[-1]['facts']['purchase_date']=='2025-02-01';p.get_by_role('heading',name='历史规则测算：¥1,000').wait_for()
  assert p.locator('.ev-result>details').get_attribute('open') is None
  shot(p,'02-2025-actual-historical-confirmation.png','#consultation-result');mark('2025 selected inquiry does not fabricate date; user-confirmed historical 1000; sources folded')
  before_plan=p.evaluate("()=>JSON.parse(localStorage.getItem('wzj-session-store-v3')).plans.length")
  p.get_by_role('button',name='保存估算',exact=True).evaluate('(b)=>{b.click();b.click()}')
  assert p.evaluate("()=>JSON.parse(localStorage.getItem('wzj-session-store-v3')).plans.length")==before_plan+1;mark('same saved estimate double click creates one plan')
  select(p,'2027');conflict='冰箱历史补贴怎么算？';n=len(calls);submit_without_wait(p,conflict)
  p.get_by_role('alert').get_by_text('与这件商品已确认的实际购买日',exact=False).wait_for()
  assert len(calls)==n and p.locator('#consultation-result').count()==0 and p.get_by_label('你想咨询的问题').input_value()==conflict
  assert p.evaluate("()=>{const s=JSON.parse(localStorage.getItem('wzj-session-store-v3'));return s.sessions.find(x=>x.id===s.activeId).confirmed_facts.purchase_date}")=='2025-02-01'
  shot(p,'02b-guide-date-conflict.png','.ev-error')
  select(p,'unknown');d=ask(p,conflict);assert calls[-1]['facts']['purchase_date']=='2025-02-01' and d['historical_amount']==1000
  mark('conflicting 2027 guide and same confirmed 2025 item blocks locally; actual date option restores 1000')
  select(p,'2026');d=ask(p,'2026年冰箱补贴多少？');assert calls[-1]['facts']=={} and calls[-1]['question']=='2026年冰箱补贴多少？' and d['historical_amount'] is None
  assert not p.get_by_role('heading',name='历史规则测算：¥1,000').is_visible();mark('explicit cross-year query clears old confirmed facts and amount')
  new(p);select(p,'2026');d=ask(p,'2025 购买冰箱补贴办理流程');assert calls[-1]['question']=='2025 购买冰箱补贴办理流程' and d['historical_amount'] is None;mark('space-delimited explicit year never receives second guide prefix')
  select(p,'2027');d=ask(p,'手机补贴怎么办？');assert d['validity']['current_policy_verified'] is False and d['historical_amount'] is None;shot(p,'03-2027-unknown.png','#consultation-result');mark('2027 current eligibility unknown')
  new(p);select(p,'2026');d=ask(p,'手机领取资格流程是什么？');assert d['historical_amount'] is None and any(s['id']=='V26-CLAIM' for s in d['sources']);assert p.locator('.ev-result>details').get_attribute('open') is None;assert p.get_by_label('办理动作清单').is_visible();shot(p,'04-2026-steps.png','#consultation-result');mark('2026 historical process and action steps, source details folded')
  new(p);d=ask(p,'2024年济南家电补贴范围是什么？');assert not d['sources'] and d['historical_amount'] is None and p.locator('.ev-no-source').is_visible();shot(p,'05-no-verified-source.png','#consultation-result');mark('no evidence gives concrete next action, not amount')
  new(p);select(p,'2025');q='买了冰箱，1级能效，优惠后成交价5000元，能领多少？';d=ask(p,q)
  p.get_by_label('产品品类',exact=True).fill('电冰箱');p.get_by_label('实际购买日期',exact=True).fill('2025-02-01');p.get_by_label('能效等级',exact=True).select_option('1级能效');p.get_by_label('优惠后成交价（元）',exact=True).fill('5000.00');p.get_by_label('我确认填写的是实际购买信息').check()
  fault[0]='network';p.get_by_role('button',name='提交已确认的信息').click();wait_error(p,'暂时无法连接本机','按确认条件重新测算');sent=calls[-1].copy();assert sent['facts']['purchase_amount']==5000
  get_price="()=>{const s=JSON.parse(localStorage.getItem('wzj-session-store-v3'));return s.sessions.find(x=>x.id===s.activeId).confirmed_facts.purchase_amount}"
  assert p.evaluate(get_price)=='5000.00';p.reload(wait_until='networkidle');wait_error(p,'上次咨询未完成','按确认条件重新测算');assert p.evaluate(get_price)=='5000.00'
  d=retry(p);assert calls[-1]==sent and d['historical_amount']==1000;mark('real HTML decimal tail-zero amount retains facts after failure and refresh, exact retry 1000','synthetic browser transport fault + actual successful estimate')
  for typ,msg,file in [('503','本机服务暂未完成','06-http-fault.png'),('malformed','无法读取的答复','07-malformed-fault.png'),('schema','结构无效','08-schema-fault.png'),('network','暂时无法连接本机','09-network-fault.png')]:
   new(p);select(p,'2026');q='手机领取资格流程？';fault[0]=typ;oldcount=len(calls);submit_without_wait(p,q);wait_error(p,msg,q,'2026');assert len(calls)==oldcount+1;sent=calls[-1].copy();shot(p,file,'.ev-error');d=retry(p);assert calls[-1]==sent and len(calls)==oldcount+2 and d['sources'];assert p.evaluate("()=>{const s=JSON.parse(localStorage.getItem('wzj-session-store-v3'));return s.sessions.find(x=>x.id===s.activeId).messages.length}")==2;mark(f'{typ} failure, preserved draft and exact one retry with 2 messages','synthetic browser fault + actual successful retry')
  new(p);select(p,'2026');q='手机领取资格流程？';delay_one(p,10000);oldcount=len(calls);submit_without_wait(p,q)
  wait_error(p,'超过等待时间',q,'2026');assert len(calls)==oldcount+1;shot(p,'10-timeout.png','.ev-error');sent=calls[-1].copy();d=retry(p);assert calls[-1]==sent;p.wait_for_timeout(2300);assert p.locator('#consultation-result').is_visible();mark('8-second timeout ignores late transport, exact retry','synthetic delayed response from actual endpoint')
  new(p);delay_one(p,2200);q='2025年冰箱补贴范围？';oldcount=len(calls);submit_without_wait(p,q);p.get_by_role('button',name='停止等待').wait_for();p.get_by_role('button',name='停止等待').click();wait_error(p,'已停止等待本轮',q)
  d=ask(p,'2026年手机领取资格流程？');assert d['sources'] and all(s['id'].startswith('V26-') for s in d['sources']);p.wait_for_timeout(2400);assert '2026' in p.locator('#consultation-result').inner_text();assert '本轮问题' in p.locator('.ev-grid main').inner_text();assert len(calls)==oldcount+2;mark('cancel then new question, late old result cannot overwrite','synthetic delayed response from actual endpoint')
  new(p);delay_one(p,900);p.get_by_label('你想咨询的问题').fill('2026年手机领取资格流程？');before=len(calls);p.get_by_role('button',name='开始咨询',exact=True).evaluate('(b)=>{b.click();b.click()}');p.locator('#consultation-result').wait_for();assert len(calls)==before+1;mark('double submit triggers one actual request')
  new(p);select(p,'2026');q='手机领取资格流程？';delay_one(p,1800);before=len(calls);submit_without_wait(p,q);p.get_by_role('button',name='停止等待').wait_for();sent=calls[-1].copy();p.reload(wait_until='networkidle');wait_error(p,'上次咨询未完成',q,'2026');shot(p,'11-refresh-interruption.png','.ev-error');d=retry(p);assert calls[-1]==sent and len(calls)==before+2;mark('refresh pending preserves exact request and selected year','synthetic slow response + actual refresh/retry')
  new(p);select(p,'2026');q='手机领取资格流程？';delay_one(p,2000);before=len(calls);submit_without_wait(p,q);p.get_by_role('button',name='停止等待').wait_for();sent=calls[-1].copy()
  p.locator('aside').get_by_text('WenzhengJinan',exact=True).click();p.get_by_role('button',name='进入系统',exact=True).click();wait_error(p,'上次咨询未完成',q,'2026')
  d=retry(p);assert calls[-1]==sent and d['sources'];p.wait_for_timeout(2200)
  assert p.locator('#consultation-result').is_visible() and len(calls)==before+2
  assert p.evaluate("()=>{const s=JSON.parse(localStorage.getItem('wzj-session-store-v3'));const a=s.sessions.find(x=>x.id===s.activeId);return [a.messages.length,a.retry_request,a.question]}")==[2,None,'']
  mark('leave to landing, re-enter, interrupted exact retry and old unmounted response cannot overwrite','synthetic slow actual response + actual component unmount/remount')
  new(p);actual_restart(p,initial)
  mobile=browser.new_page(viewport={'width':380,'height':900});setup(mobile);enter(mobile)
  assert mobile.evaluate('document.documentElement.scrollWidth<=innerWidth+1');mobile.get_by_label('咨询政策年份').select_option('2027');d=ask(mobile,'冰箱补贴怎么办？');assert d['historical_amount'] is None and mobile.evaluate('document.querySelector(".ev-workspace").scrollWidth<=document.querySelector(".ev-workspace").clientWidth+1')
  shot(mobile,'14-mobile-guide.png','.ev-first-guide');shot(mobile,'15-mobile-current-unknown.png','#consultation-result');mark('380px mobile guide, actual current unknown, no horizontal overflow')
  assert not errors and not external
  (OUT/'proof.json').write_text(json.dumps({'passed':len(checks),'checks':checks,'page_errors':errors,'external_requests':external,'api_requests':len(calls),'screenshots':screens,'actual_service_restart':real_restart},ensure_ascii=False,indent=2),encoding='utf8')
  print(json.dumps({'passed':len(checks),'errors':errors,'external':external,'api_requests':len(calls),'actual_restart':real_restart},ensure_ascii=False));mobile.close();p.close();browser.close()
except BaseException:
 (OUT/'negative-proof.json').write_text(json.dumps({'checks':checks,'page_errors':errors,'external_requests':external,'api_requests':len(calls),'actual_restart':real_restart},ensure_ascii=False,indent=2),encoding='utf8')
 raise

finally:
 for proc in reversed(owned):stop_owned(proc)
