import React,{useState,useEffect,useRef,useCallback} from 'react';
import {CheckCircle2,Cpu,Globe,Zap,ShieldCheck,FileText,Calculator,ChevronRight,X} from 'lucide-react';
import EvidenceWorkspace from './EvidenceWorkspace.jsx';
import PoliciesModule from './PoliciesModule.jsx';
import PlansModule from './PlansModule.jsx';
import {requestAnswer,RECOVERY_MESSAGES} from './consultationRequest.mjs';
import {loadState,persistState,activeSession,createSession,switchSession,deleteSession,setQuestion,setGuideYear,editField,prepareSubmission,prepareRetry,completeSubmission,failSubmission,savePlan,openPlan,selectEvidence} from './sessionStore.mjs';
const API_BASE=import.meta.env.VITE_API_BASE_URL||window.location.origin;
const NAV=[{id:'chat',icon:ShieldCheck,label:'政策助手'},{id:'policies',icon:FileText,label:'政策库'},{id:'plans',icon:Calculator,label:'我的方案'}];
const getStorage=()=>{try{return localStorage}catch{return null}};
const getSessionValue=k=>{try{return sessionStorage.getItem(k)}catch{return null}};
const setSessionValue=(k,v)=>{try{sessionStorage.setItem(k,v)}catch{/* local browser storage unavailable */}};

// Optional service information, never a mandatory marketing gate.
const LandingPage=({onStart})=><div className="civic-info">
 <header><div className="civic-info-brand"><Cpu size={19}/><span>问政济南</span></div><button className="civic-info-action" onClick={()=>onStart('chat')}>进入系统</button></header>
 <main><p className="civic-info-kicker">服务说明 · 消费品以旧换新</p><h1>咨询有依据，结论有边界。</h1><p>你可以查找家电和数码补贴的历史规定、核对办理条件，或在确认实际购买信息后估算历史金额。</p>
 <div className="civic-info-rule"><h2>现在能否办理？</h2><p>已核 2025、2026 年济南政策及 2027 年国家层面通知。济南现行具体实施、个人资格和资金仍需官方确认，不以旧政策替代。</p></div>
 <div className="civic-info-rule"><h2>咨询怎样进行？</h2><p>直接提问，必要时补充购买日期或商品信息，查看办理下一步和真实出处。在线咨询失败时，明确显示本地可核验依据，不重复发送。</p></div>
 <button className="civic-info-action" onClick={()=>onStart('chat')}>返回咨询</button></main>
</div>;

const MainApp=({onBack,initialModule='chat'})=>{
 const [activeModule,setActiveModule]=useState(initialModule==='service'?'chat':initialModule),[showMobileMenu,setShowMobileMenu]=useState(false),[health,setHealth]=useState({status:'unknown'}),[selectedSource,setSelectedSource]=useState(null),[store,setStore]=useState(()=>loadState(getStorage())),storeRef=useRef(store),requests=useRef(new Map()),alive=useRef(true),healthRequest=useRef(null),[storageError,setStorageError]=useState('');
 const session=activeSession(store); const nav=tab=>{setActiveModule(tab);setShowMobileMenu(false);setSessionValue('wzj-original-module',tab)};
 function apply(fn){const next=fn(storeRef.current);storeRef.current=next;setStore(next);setStorageError(persistState(getStorage(),next)?'':'本地空间不足或不可用，本次记录仅保留在内存。');return next;}
 const refreshHealth=useCallback(async()=>{healthRequest.current?.abort();const c=new AbortController();healthRequest.current=c;setHealth(h=>({...h,checking:true}));try{const r=await fetch(`${API_BASE}/api/health`,{signal:c.signal,cache:'no-store'});if(!r.ok)throw Error('health');const h=await r.json();if(healthRequest.current===c&&!c.signal.aborted)setHealth({...h,checking:false})}catch{if(healthRequest.current===c&&!c.signal.aborted)setHealth({status:'unknown',checking:false})}},[]);
 useEffect(()=>{refreshHealth();return()=>healthRequest.current?.abort()},[refreshHealth]);
 useEffect(()=>{alive.current=true;const current=requests.current;return()=>{alive.current=false;for(const item of current.values())item.controller.abort();current.clear()}},[]);
 async function runSubmission(submitted){
  if(!submitted)return;
  apply(()=>submitted.state);
  if(submitted.blocked)return;
  const controller=new AbortController();requests.current.set(submitted.token,{controller,submitted});
  try{
   const data=await requestAnswer(`${API_BASE}/api/answer`,submitted.request,{controller,...(health.mode==='online_evaluation'?{timeoutMs:30000}:{})});
   if(!alive.current)return;
   if(storeRef.current.sessions.some(s=>s.id===submitted.sessionId&&s.pending===submitted.token))setHealth(h=>({...h,status:'healthy'}));
   apply(s=>completeSubmission(s,submitted,data));
  }catch(e){
   if(!alive.current)return;
   if(['network','timeout'].includes(e.kind)&&storeRef.current.sessions.some(s=>s.id===submitted.sessionId&&s.pending===submitted.token))setHealth(h=>({...h,status:'unknown'}));
   apply(s=>failSubmission(s,submitted,e.message||RECOVERY_MESSAGES.network));
  }finally{requests.current.delete(submitted.token)}
 }
 function cancelWait(){
  const token=activeSession(storeRef.current).pending,item=requests.current.get(token);if(!item)return;
  apply(s=>failSubmission(s,item.submitted,RECOVERY_MESSAGES.cancelled));item.controller.abort()
 }
 const controller={store,session,storageError,health,refreshHealth,updateQuestion:v=>apply(s=>setQuestion(s,s.activeId,v)),setGuideYear:v=>apply(s=>setGuideYear(s,s.activeId,v)),retry:()=>runSubmission(prepareRetry(storeRef.current,storeRef.current.activeId)),cancelWait,editField:(k,v)=>apply(s=>editField(s,s.activeId,k,v)),confirmFields:values=>{const next=apply(s=>{let state=s;for(const key of ['product_category','purchase_date','energy_level','purchase_amount'])if(key in values)state=editField(state,s.activeId,key,values[key]);return state});return activeSession(next).confirmed_facts},newChat:()=>{apply(createSession);nav('chat')},selectSession:id=>{apply(s=>switchSession(s,id));nav('chat')},deleteSession:id=>{if(window.confirm('删除此会话及其保存方案？'))apply(s=>deleteSession(s,id))},selectEvidence:m=>apply(s=>selectEvidence(s,s.activeId,m)),save:m=>apply(s=>savePlan(s,s.activeId,m)),openPlan:p=>{apply(s=>openPlan(s,p));nav('chat')},deletePlan:id=>{if(window.confirm('删除这份本机方案？'))apply(s=>({...s,plans:s.plans.filter(p=>p.id!==id)}))},openSource:s=>{setSelectedSource(s);nav('policies')},ask:(text,options)=>runSubmission(prepareSubmission(storeRef.current,storeRef.current.activeId,text,undefined,options))};
 return <div className="civic-app flex h-screen bg-slate-50 font-sans overflow-hidden animate-fade-in">
 <aside className="hidden md:flex flex-col w-64 bg-white border-r border-slate-200 z-20 transition-all duration-300 shadow-sm">
        <button type="button" aria-label="查看服务说明" className="h-20 flex items-center px-6 text-left border-b border-slate-100 cursor-pointer hover:bg-slate-50 transition-colors" onClick={onBack}>
          <div className="w-10 h-10 bg-gradient-to-tr from-blue-600 to-indigo-600 rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg shadow-blue-500/20">
            <Cpu size={20} className="text-white" />
          </div>
          <div className="ml-3">
            <h1 className="font-bold text-lg text-slate-800 tracking-tight">问政济南</h1>
            <p className="text-[10px] text-slate-400 font-medium uppercase tracking-wider">WenzhengJinan</p>
          </div>
        </button>


 <nav className="flex-1 py-6 px-4 space-y-2" aria-label="主导航">{NAV.map(item=><button key={item.id} aria-current={activeModule===item.id?'page':undefined} onClick={()=>nav(item.id)} className={`w-full flex items-center px-4 py-3.5 rounded-xl transition-all duration-200 group ${activeModule===item.id?'bg-blue-600 text-white shadow-md shadow-blue-200':'text-slate-500 hover:bg-slate-50 hover:text-slate-900'}`}><item.icon size={20} className={activeModule===item.id?'text-white':'text-slate-400 group-hover:text-slate-600'}/><span className="ml-3 font-medium text-sm">{item.label}</span>{activeModule===item.id&&<ChevronRight size={16} className="ml-auto opacity-70"/>}</button>)}</nav>
 <div className="p-4 border-t border-slate-100"><div className="bg-slate-50 border border-slate-100 p-4 rounded-2xl"><p className="text-xs font-bold text-slate-400 uppercase mb-3 tracking-wider">服务说明</p><div className="space-y-3"><div className="flex items-center justify-between"><div className="flex items-center gap-2"><Globe size={14} className="text-blue-500"/><span className="text-xs font-medium text-slate-600">历史归档</span></div><span className="text-[10px] bg-green-100 text-green-700 px-1.5 py-0.5 rounded font-bold">{['offline_evidence','online_assisted'].includes(health.mode)?'本地证据':health.mode==='online_evaluation'?'已核依据':health.kb_ready?'已就绪':'未核验'}</span></div><div className="flex items-center justify-between"><div className="flex items-center gap-2"><Zap size={14} className="text-orange-500"/><span className="text-xs font-medium text-slate-600">服务状态</span></div><span className="text-[10px] text-slate-500">{health.status==='healthy'?'本机正常':'未核验'}</span></div><p className="text-xs text-slate-500">2025 归档、2026 已核网页；2027 新申请政策与实际资格未核验。</p></div></div></div>
 </aside>
 <main className="flex-1 relative flex flex-col h-full overflow-hidden bg-slate-50/50">
        <header className="md:hidden h-16 bg-white border-b border-slate-200 flex items-center justify-between px-4 z-30">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
              <Cpu size={18} className="text-white" />
            </div>
            <span className="font-bold text-lg text-slate-800">问政济南</span>
          </div>
          <button aria-label="切换导航菜单" aria-expanded={showMobileMenu} onClick={() => setShowMobileMenu(!showMobileMenu)} className="p-2 text-slate-600">
            {showMobileMenu ? <X size={24} /> : <div className="space-y-1.5"><div className="w-6 h-0.5 bg-current rounded-full"></div><div className="w-6 h-0.5 bg-current rounded-full"></div></div>}
          </button>
        </header>


 {showMobileMenu&&<div className="absolute top-16 left-0 w-full bg-white border-b border-slate-200 shadow-xl z-20 md:hidden p-4 space-y-2 animate-fade-in" aria-label="移动导航">{NAV.map(item=><button key={item.id} onClick={()=>nav(item.id)} className={`w-full text-left px-4 py-4 rounded-xl font-medium flex items-center justify-between ${activeModule===item.id?'bg-blue-50 text-blue-600':'text-slate-600'}`}>{item.label}{activeModule===item.id&&<CheckCircle2 size={16}/>}</button>)}</div>}
 <div className="flex-1 overflow-hidden relative">{activeModule==='chat'&&<EvidenceWorkspace controller={controller}/>} {activeModule==='policies'&&<PoliciesModule selectedSource={selectedSource} onSelect={setSelectedSource} onReturn={()=>nav('chat')}/>} {activeModule==='plans'&&<PlansModule controller={controller}/>}</div>
 </main></div>
};

const App = () => {
  const [started, setStarted] = useState(()=>getSessionValue('wzj-original-started')!=='0');
  const [initialModule, setInitialModule] = useState(()=>getSessionValue('wzj-original-module')||'chat');

  // 全局动画样式
  useEffect(() => {
    const style = document.createElement('style');
    style.innerHTML = `
      @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(20px); }
        to { opacity: 1; transform: translateY(0); }
      }
      @keyframes fadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
      }
      html { scroll-behavior: smooth; }
      .animate-fade-in-up { animation: fadeInUp 0.6s ease-out forwards; }
      .animate-fade-in { animation: fadeIn 0.4s ease-out forwards; }
      .scrollbar-hide::-webkit-scrollbar { display: none; }
    `;
    document.head.appendChild(style);
    return () => document.head.removeChild(style);
  }, []);

  if (started) {
    return <MainApp initialModule={initialModule} onBack={() => {setSessionValue('wzj-original-started','0');setStarted(false);}} />;
  } else {
    return <LandingPage onStart={(module) => { setInitialModule(module);setSessionValue('wzj-original-module',module==='service'?'chat':module);setSessionValue('wzj-original-started','1');setStarted(true); }} />;
  }
};

export default App;
