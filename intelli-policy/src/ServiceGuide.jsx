import React, { useState } from 'react';
import { isReviewedHistoricalEstimate } from './policyEstimateView.mjs';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const NATIONAL = ['电冰箱', '洗衣机', '电视机', '空调', '电脑', '热水器'];
const LOCAL = ['扫地机器人（含洗地机）', '助行类外骨骼机器人', '智能马桶', '吸油烟机', '家用燃气灶（含集成灶）', '净水器', '洗碗机', '助听器', '数码相机', '运动相机（含云台相机、全景相机）', '电饭煲', '破壁机', '电压力锅', '微蒸烤一体机'];
const CATEGORIES = [...NATIONAL, ...LOCAL];
const STORAGE_KEY = 'appliance-service-plan';

const readSavedPlan = () => {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (!value) return null;
    const plan = JSON.parse(value);
    if (!plan || typeof plan !== 'object' || !CATEGORIES.includes(plan.product_category) ||
        !Number.isFinite(Number(plan.purchase_amount)) || typeof plan.purchase_date !== 'string' ||
        typeof plan.energy_level !== 'string') {
      localStorage.removeItem(STORAGE_KEY);
      return null;
    }
    return plan;
  } catch {
    return null;
  }
};

export default function ServiceGuide() {
  const [savedPlan, setSavedPlan] = useState(readSavedPlan);
  const [form, setForm] = useState(() => savedPlan ? {
    product_category: savedPlan.product_category,
    purchase_amount: String(savedPlan.purchase_amount),
    energy_level: savedPlan.energy_level,
    purchase_date: savedPlan.purchase_date,
  } : { product_category: '电冰箱', purchase_amount: '5000', energy_level: '1级能效', purchase_date: new Date().toLocaleDateString('sv-SE') });
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [saved, setSaved] = useState(false);

  const update = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));
  const estimate = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    setSaved(false);
    try {
      const response = await fetch(`${API_BASE}/api/service/appliance-estimate`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...form, purchase_amount: Number(form.purchase_amount) }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '暂时无法完成测算');
      setResult(data);
    } catch (requestError) {
      setError(requestError.message || '服务暂时不可用，请稍后重试');
      setResult(null);
    } finally { setLoading(false); }
  };

  const savePlan = () => {
    if (!isReviewedHistoricalEstimate(result)) return;
    const plan = { ...result, saved_at: new Date().toISOString() };
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(plan));
      setSavedPlan(plan);
      setSaved(true);
      setError('');
    } catch {
      setError('浏览器未能保存方案。请检查本机存储空间或隐私设置后重试。');
    }
  };

  const removePlan = () => {
    try {
      localStorage.removeItem(STORAGE_KEY);
      setSavedPlan(null);
      setSaved(false);
      setError('');
    } catch {
      setError('无法删除本机保存的方案，请检查浏览器存储设置。');
    }
  };

  return <div className="h-full overflow-y-auto p-4 md:p-8"><div className="max-w-4xl mx-auto space-y-6">
    <header><p className="text-sm font-semibold text-emerald-700">家电以旧换新</p><h2 className="mt-1 text-2xl font-bold text-slate-900">看看补贴怎么估算，接下来要确认什么</h2><p className="mt-2 text-slate-600">填写计划购买信息，获得规则测算和可追溯的政策来源。</p></header>
    <section aria-label="我的方案" className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
      <h3 className="font-semibold text-emerald-950">我的方案</h3>
      {savedPlan ? <div className="mt-2 flex flex-wrap items-center justify-between gap-3 text-sm text-emerald-950"><p>已保存：{savedPlan.product_category}，预算 ¥{Number(savedPlan.purchase_amount).toLocaleString()}；旧测算结果需重新核验</p><button type="button" onClick={() => { setForm({ product_category: savedPlan.product_category, purchase_amount: String(savedPlan.purchase_amount), energy_level: savedPlan.energy_level, purchase_date: savedPlan.purchase_date }); setResult(null); }} className="rounded-lg border border-emerald-800 px-3 py-2 font-medium">继续编辑这份方案</button></div> : <p className="mt-1 text-sm text-emerald-900">完成测算后可保存到本机，之后回来继续修改。</p>}
    </section>
    <form onSubmit={estimate} className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 md:grid-cols-2">
      <label className="text-sm font-medium">家电品类<select aria-label="家电品类" className="mt-2 block w-full rounded-lg border border-slate-300 p-3" value={form.product_category} onChange={update('product_category')}>{CATEGORIES.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label className="text-sm font-medium">优惠后成交价（元）<input aria-label="优惠后成交价" type="number" min="1" step="1" required className="mt-2 block w-full rounded-lg border border-slate-300 p-3" value={form.purchase_amount} onChange={update('purchase_amount')} /></label>
      <label className="text-sm font-medium">能效或水效等级<select aria-label="能效等级" className="mt-2 block w-full rounded-lg border border-slate-300 p-3" value={form.energy_level} onChange={update('energy_level')}>
        {NATIONAL.includes(form.product_category) ? <><option>1级能效</option><option>1级水效</option><option>2级能效</option><option>无能效</option></> : <option>不限</option>}
      </select></label>
      <label className="text-sm font-medium">计划购买日期<input aria-label="计划购买日期" type="date" required className="mt-2 block w-full rounded-lg border border-slate-300 p-3" value={form.purchase_date} onChange={update('purchase_date')} /></label>
      <button disabled={loading} className="rounded-xl bg-emerald-800 px-5 py-3 font-semibold text-white disabled:opacity-60 md:col-span-2">{loading ? '正在测算…' : '测算补贴并查看办理提示'}</button>
    </form>
    {error && <p role="alert" className="rounded-xl bg-amber-50 p-4 text-amber-900">{error}</p>}
    {result && <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5" aria-live="polite">
      {savedPlan && <p className="text-xs text-slate-500">本机保存于 {new Date(savedPlan.saved_at).toLocaleString()}</p>}
      <div><p className="text-sm text-slate-500">规则测算金额</p><p className="text-3xl font-bold text-emerald-800">{isReviewedHistoricalEstimate(result) ? `¥${result.subsidy.toLocaleString()}（历史算例）` : '无法核验，未计算金额'}</p></div>
      <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">{result.policy_status}</p>
      <div><h3 className="font-semibold">计算过程</h3><pre className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{result.calculation}</pre></div>
      <div className="text-sm"><h3 className="font-semibold">政策依据</h3><p className="mt-1">{result.policy_source || '规则来源未配置'}</p><p className="text-slate-500">{result.source_file || '来源文件未配置'}</p>{isReviewedHistoricalEstimate(result) && <p className="break-all text-xs text-slate-500">版本 {result.policy_provenance.schema_version} / 规则 SHA-256 {result.policy_provenance.snapshot_sha256} / 来源 SHA-256 {result.policy_provenance.source_sha256}（第 3–4 页）</p>}{result.source_url && <a className="mt-2 inline-block text-emerald-800 underline" href={result.source_url} target="_blank" rel="noreferrer">查看济南市商务局原文</a>}</div>
      <div className="rounded-lg border border-slate-200 p-3 text-sm"><h3 className="font-semibold">办理前还需确认</h3><p className="mt-1">{result.application_status}</p>{result.qualification_url && <a className="mt-2 inline-block text-emerald-800 underline" href={result.qualification_url} target="_blank" rel="noreferrer">前往爱山东政务服务平台</a>}<p className="mt-2 text-slate-600">系统未连接资格核验与资金余额；最终结果以官方平台、产品目录和参与商户核验为准。</p></div>
      <button disabled={!isReviewedHistoricalEstimate(result)} onClick={savePlan} className="rounded-lg border border-emerald-800 px-4 py-2 text-sm font-semibold text-emerald-900">{saved ? '已保存在本机' : '保存这份测算方案'}</button>
      {savedPlan && <button onClick={removePlan} className="ml-2 rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-600">删除本机方案</button>}
    </section>}
  </div></div>;
}
