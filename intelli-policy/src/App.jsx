import React,{useState,useEffect,useRef} from 'react';
import {ArrowRight,CheckCircle2,Cpu,Database,Github,Globe,Layers,User,Zap,ShieldCheck,FileText,Calculator,ChevronRight,X} from 'lucide-react';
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

const LandingPage = ({ onStart }) => {
  // 平滑滚动函数
  const scrollToSection = (id) => {
    const element = document.getElementById(id);
    if (element) {
      element.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <div className="civic-landing min-h-screen bg-slate-50 flex flex-col relative font-sans selection:bg-blue-100 overflow-x-hidden">
      
      {/* 顶部导航 */}
      <header className="sticky top-0 z-40 bg-white/70 backdrop-blur-md border-b border-slate-200/50">
        <div className="flex justify-between items-center px-8 py-4 max-w-7xl mx-auto w-full">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-white shadow-lg shadow-blue-500/30">
              <Cpu size={18} />
            </div>
            <span className="font-bold text-xl text-slate-800 tracking-tight">WenzhengJinan</span>
          </div>
          <div className="flex gap-8 text-sm font-medium text-slate-600">
            <button onClick={() => scrollToSection('tech')} className="hover:text-blue-600 transition-colors">服务说明</button>
            <button onClick={() => scrollToSection('solutions')} className="hover:text-blue-600 transition-colors">解决方案</button>
            <button onClick={() => scrollToSection('team')} className="hover:text-blue-600 transition-colors">核心能力</button>
          </div>
          <button 
            onClick={() => onStart('chat')}
            className="px-5 py-2 bg-slate-900 text-white text-sm font-bold rounded-full hover:bg-blue-600 transition-all hover:shadow-lg"
          >
            进入系统
          </button>
        </div>
      </header>

      {/* Hero 区域 */}
      <section className="relative pt-20 pb-32 flex flex-col items-center justify-center text-center px-4 max-w-5xl mx-auto">
        <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white border border-blue-100 shadow-sm text-blue-600 text-xs font-bold mb-8 animate-fade-in-up">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-blue-500"></span>
          </span>
          可追溯政策证据 · 本地已审阅历史归档
        </div>

        <h1 className="text-5xl md:text-6xl font-extrabold text-slate-900 tracking-tight mb-4 animate-fade-in-up delay-100">
          问政济南<span className="text-blue-600 mx-2">·</span>AI 政策顾问
        </h1>
        
        <h2 className="text-2xl md:text-3xl font-medium text-slate-600 mb-6 animate-fade-in-up delay-200">
          先核验来源，再谈金额
        </h2>

        <div className="flex items-center justify-center gap-6 text-sm text-slate-500 mb-10 animate-fade-in-up delay-300">
          <span><strong className="text-slate-900 text-lg">问政策</strong> 了解办理条件</span>
          <span className="text-slate-200">|</span>
          <span><strong className="text-slate-900 text-lg">算补贴</strong> 规划换新预算</span>
          <span className="text-slate-200">|</span>
          <span><strong className="text-slate-900 text-lg">查依据</strong> 核对政策来源</span>
        </div>

        <p className="text-lg text-slate-500 max-w-2xl mx-auto mb-12 leading-relaxed animate-fade-in-up delay-400">
          从输入事实到归档原文、适用日期与可复算公式。<br/>
          当前政策和实际资格尚未核验；未知规则不出具自动金额。
        </p>

        <div className="flex flex-col sm:flex-row gap-4 animate-fade-in-up delay-400">
          <button 
            onClick={() => onStart('chat')}
            className="group relative inline-flex items-center justify-center px-8 py-4 text-lg font-bold text-white transition-all duration-200 bg-blue-600 rounded-full focus:outline-none hover:bg-blue-700 hover:shadow-xl hover:shadow-slate-300 hover:-translate-y-1"
          >
            立即体验证据问答
            <ArrowRight className="ml-2 w-5 h-5 group-hover:translate-x-1 transition-transform" />
          </button>
          <button
            onClick={() => window.open('https://github.com/juntinglu-229/policy-agent', '_blank')}
            className="inline-flex items-center justify-center px-8 py-4 text-lg font-medium text-slate-700 transition-all duration-200 bg-white border border-slate-200 rounded-full hover:bg-slate-50 hover:border-blue-300 hover:text-blue-600 group"
          >
            <Github size={20} className="mr-2 fill-slate-700 group-hover:fill-blue-600 transition-colors" />
            查看项目源码
          </button>
        </div>
      </section>

      <section id="services" className="bg-white px-5 py-16 md:px-8 md:py-20">
        <div className="mx-auto max-w-6xl">
          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div><p className="text-sm font-semibold text-emerald-700">从这里开始</p><h2 className="mt-2 text-3xl font-bold text-slate-900">你想先做什么？</h2><p className="mt-2 text-slate-600">选一个任务开始，随时查看政策出处。</p></div>
            <span className="text-sm text-slate-500">济南消费品以旧换新服务</span>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            {[
              { module: 'service', title: '估算家电补贴', detail: '按品类、价格和能效等级测算，并查看政策依据。', action: '开始测算' },
              { module: 'chat', title: '咨询政策问题', detail: '查看归档原文、历史补贴、办理条件和相关原文。', action: '开始咨询' },
              { module: 'policies', title: '查找政策文件', detail: '搜索政策文件和相关片段，核对原文出处。', action: '查政策' },
            ].map((item) => <button key={item.module} onClick={() => onStart(item.module)} className="group rounded-2xl border border-slate-200 bg-slate-50 p-6 text-left transition hover:-translate-y-0.5 hover:border-emerald-700 hover:bg-white hover:shadow-lg focus-visible:outline-emerald-800">
              <h3 className="text-xl font-bold text-slate-900">{item.title}</h3><p className="mt-3 min-h-12 text-sm leading-6 text-slate-600">{item.detail}</p><span className="mt-5 inline-flex items-center font-semibold text-emerald-800">{item.action}<ArrowRight className="ml-2 h-4 w-4 transition-transform group-hover:translate-x-1" /></span>
            </button>)}
          </div>
        </div>
      </section>

      {/* 核心技术板块 */}
      <section id="tech" className="py-24 bg-white relative z-10">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-16">
            <h3 className="text-blue-600 font-bold tracking-wider uppercase mb-2">Policy Services</h3>
            <h2 className="text-3xl md:text-4xl font-extrabold text-slate-900">我们能帮你查什么</h2>
          </div>
          <div className="grid md:grid-cols-3 gap-8">
            {[
              { icon: Database, title: "可追溯归档检索", desc: "本机已审阅归档按业务对象、条款维度查证，来源含文号、页码与摘要。" },
              { icon: Layers, title: "同维度证据对比", desc: "将范围、标准或办理分别匹配双方真实归档；任一侧缺失则明确无法核验。" },
              { icon: Zap, title: "历史规则门控", desc: "仅在确认真实购买条件与归档规则后计算历史金额，未知条件不自动填充。" }
            ].map((item, i) => (
              <div key={i} className="p-8 rounded-2xl bg-slate-50 hover:bg-blue-50/50 transition-colors border border-slate-100">
                <div className="w-14 h-14 bg-white rounded-xl shadow-sm flex items-center justify-center text-blue-600 mb-6">
                  <item.icon size={28} />
                </div>
                <h4 className="text-xl font-bold text-slate-800 mb-3">{item.title}</h4>
                <p className="text-slate-600 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 解决方案板块 */}
      <section id="solutions" className="py-24 bg-slate-50 relative z-10">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-16">
            <h3 className="text-indigo-600 font-bold tracking-wider uppercase mb-2">Solutions</h3>
            <h2 className="text-3xl md:text-4xl font-extrabold text-slate-900">全场景解决方案</h2>
          </div>
          <div className="grid md:grid-cols-2 gap-8">
            <div className="p-8 bg-white rounded-2xl shadow-sm border border-slate-200/60 flex gap-6 items-start hover:shadow-md transition-shadow">
              <div className="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center text-blue-600 flex-shrink-0">
                <User size={32} />
              </div>
              <div>
                <h4 className="text-xl font-bold text-slate-800 mb-2">面向普通市民</h4>
                <ul className="space-y-2 text-slate-600">
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 本机历史政策证据问答</li>
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 已确认事实的历史补贴测算</li>
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 补贴申领流程指引</li>
                </ul>
              </div>
            </div>
            <div className="p-8 bg-white rounded-2xl shadow-sm border border-slate-200/60 flex gap-6 items-start hover:shadow-md transition-shadow">
              <div className="w-16 h-16 bg-indigo-100 rounded-full flex items-center justify-center text-indigo-600 flex-shrink-0">
                <Globe size={32} />
              </div>
              <div>
                <h4 className="text-xl font-bold text-slate-800 mb-2">面向政府部门</h4>
                <ul className="space-y-2 text-slate-600">
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 历史归档原文及版本核验</li>
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 多政策条款差异对比</li>
                  <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-green-500" /> 可重放证据与明确拒答</li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 核心能力板块 */}
      <section id="team" className="py-24 bg-white relative z-10 border-t border-slate-100">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-16">
            <h3 className="text-slate-400 font-bold tracking-wider uppercase mb-2">Capabilities</h3>
            <h2 className="text-3xl md:text-4xl font-extrabold text-slate-900">核心能力</h2>
          </div>
          <div className="grid md:grid-cols-3 gap-8">
            {[
              { role: "知识库与数据层", task: "本机已审阅的 2025 年归档与已核对的 2026 年官方网页摘要，条款引用与摘要校验。", icon: Database },
              { role: "智能体编排层", task: "统一问答意图与事实确认、历史测算、同维度比较和会话隔离。", icon: Cpu },
              { role: "应用与评测层", task: "FastAPI 服务、React 前端、可复算公式及审计证据重放。", icon: Layers }
            ].map((item, i) => (
              <div key={i} className="text-center p-6 rounded-2xl hover:bg-slate-50 transition-colors">
                <div className="w-20 h-20 bg-slate-100 rounded-full flex items-center justify-center mx-auto mb-6 text-slate-600">
                  <item.icon size={32} />
                </div>
                <h4 className="text-lg font-bold text-slate-800 mb-2">{item.role}</h4>
                <p className="text-slate-500 text-sm leading-relaxed">{item.task}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
      
      <footer className="py-8 bg-slate-900 text-center text-slate-500 text-sm relative z-10">
        <div className="mb-4 flex justify-center gap-4">
          <span className="w-2 h-2 rounded-full bg-slate-700"></span>
          <span className="w-2 h-2 rounded-full bg-slate-700"></span>
          <span className="w-2 h-2 rounded-full bg-slate-700"></span>
        </div>
        © 2026 问政济南. Powered by React & Tailwind CSS.
      </footer>
    </div>
  );
};


const MainApp=({onBack,initialModule='chat'})=>{
 const [activeModule,setActiveModule]=useState(initialModule==='service'?'chat':initialModule),[showMobileMenu,setShowMobileMenu]=useState(false),[health,setHealth]=useState({status:'unknown'}),[selectedSource,setSelectedSource]=useState(null),[store,setStore]=useState(()=>loadState(getStorage())),storeRef=useRef(store),requests=useRef(new Map()),alive=useRef(true),[storageError,setStorageError]=useState('');
 const session=activeSession(store); const nav=tab=>{setActiveModule(tab);setShowMobileMenu(false);setSessionValue('wzj-original-module',tab)};
 function apply(fn){const next=fn(storeRef.current);storeRef.current=next;setStore(next);setStorageError(persistState(getStorage(),next)?'':'本地空间不足或不可用，本次记录仅保留在内存。');return next;}
 useEffect(()=>{const c=new AbortController();fetch(`${API_BASE}/api/health`,{signal:c.signal}).then(r=>r.ok?r.json():Promise.reject(Error('health'))).then(setHealth).catch(()=>{});return()=>c.abort()},[]);
 useEffect(()=>{alive.current=true;const current=requests.current;return()=>{alive.current=false;for(const item of current.values())item.controller.abort();current.clear()}},[]);
 async function runSubmission(submitted){
  if(!submitted)return;
  apply(()=>submitted.state);
  if(submitted.blocked)return;
  const controller=new AbortController();requests.current.set(submitted.token,{controller,submitted});
  try{
   const data=await requestAnswer(`${API_BASE}/api/answer`,submitted.request,{controller});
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
 const controller={store,session,storageError,updateQuestion:v=>apply(s=>setQuestion(s,s.activeId,v)),setGuideYear:v=>apply(s=>setGuideYear(s,s.activeId,v)),retry:()=>runSubmission(prepareRetry(storeRef.current,storeRef.current.activeId)),cancelWait,editField:(k,v)=>apply(s=>editField(s,s.activeId,k,v)),confirmFields:values=>{const next=apply(s=>{let state=s;for(const key of ['product_category','purchase_date','energy_level','purchase_amount'])if(key in values)state=editField(state,s.activeId,key,values[key]);return state});return activeSession(next).confirmed_facts},newChat:()=>{apply(createSession);nav('chat')},selectSession:id=>{apply(s=>switchSession(s,id));nav('chat')},deleteSession:id=>{if(window.confirm('删除此会话及其保存方案？'))apply(s=>deleteSession(s,id))},selectEvidence:m=>apply(s=>selectEvidence(s,s.activeId,m)),save:m=>apply(s=>savePlan(s,s.activeId,m)),openPlan:p=>{apply(s=>openPlan(s,p));nav('chat')},deletePlan:id=>{if(window.confirm('删除这份本机方案？'))apply(s=>({...s,plans:s.plans.filter(p=>p.id!==id)}))},openSource:s=>{setSelectedSource(s);nav('policies')},ask:(text,options)=>runSubmission(prepareSubmission(storeRef.current,storeRef.current.activeId,text,undefined,options))};
 return <div className="civic-app flex h-screen bg-slate-50 font-sans overflow-hidden animate-fade-in">
 <aside className="hidden md:flex flex-col w-64 bg-white border-r border-slate-200 z-20 transition-all duration-300 shadow-sm">
        <div className="h-20 flex items-center px-6 border-b border-slate-100 cursor-pointer hover:bg-slate-50 transition-colors" onClick={onBack}>
          <div className="w-10 h-10 bg-gradient-to-tr from-blue-600 to-indigo-600 rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg shadow-blue-500/20">
            <Cpu size={20} className="text-white" />
          </div>
          <div className="ml-3">
            <h1 className="font-bold text-lg text-slate-800 tracking-tight">问政济南</h1>
            <p className="text-[10px] text-slate-400 font-medium uppercase tracking-wider">WenzhengJinan</p>
          </div>
        </div>


 <nav className="flex-1 py-6 px-4 space-y-2" aria-label="主导航">{NAV.map(item=><button key={item.id} onClick={()=>nav(item.id)} className={`w-full flex items-center px-4 py-3.5 rounded-xl transition-all duration-200 group ${activeModule===item.id?'bg-blue-600 text-white shadow-md shadow-blue-200':'text-slate-500 hover:bg-slate-50 hover:text-slate-900'}`}><item.icon size={20} className={activeModule===item.id?'text-white':'text-slate-400 group-hover:text-slate-600'}/><span className="ml-3 font-medium text-sm">{item.label}</span>{activeModule===item.id&&<ChevronRight size={16} className="ml-auto opacity-70"/>}</button>)}</nav>
 <div className="p-4 border-t border-slate-100"><div className="bg-slate-50 border border-slate-100 p-4 rounded-2xl"><p className="text-xs font-bold text-slate-400 uppercase mb-3 tracking-wider">服务说明</p><div className="space-y-3"><div className="flex items-center justify-between"><div className="flex items-center gap-2"><Globe size={14} className="text-blue-500"/><span className="text-xs font-medium text-slate-600">历史归档</span></div><span className="text-[10px] bg-green-100 text-green-700 px-1.5 py-0.5 rounded font-bold">{health.mode==='offline_evidence'?'本地证据':health.kb_ready?'已就绪':'未就绪'}</span></div><div className="flex items-center justify-between"><div className="flex items-center gap-2"><Zap size={14} className="text-orange-500"/><span className="text-xs font-medium text-slate-600">服务状态</span></div><span className="text-[10px] text-slate-500">{health.status==='healthy'?'本机正常':'未核验'}</span></div><p className="text-xs text-slate-500">2025 归档、2026 已核网页；2027 新申请政策与实际资格未核验。</p></div></div></div>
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
  const [started, setStarted] = useState(()=>getSessionValue('wzj-original-started')==='1');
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
