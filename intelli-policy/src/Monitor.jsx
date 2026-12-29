import React, { useState, useEffect, useRef } from 'react';
import { RefreshCw, Database, Zap, CheckCircle2, AlertCircle, Clock, TrendingUp } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const KpiCard = ({ label, value, unit, status, sub }) => {
  const statusColors = {
    good: 'text-emerald-600',
    warn: 'text-amber-500',
    bad: 'text-red-500',
    neutral: 'text-slate-700',
  };
  return (
    <div className="bg-white rounded-2xl p-5 border border-slate-100 shadow-sm">
      <p className="text-xs text-slate-400 font-medium mb-2">{label}</p>
      <p className={`text-3xl font-extrabold tracking-tight ${statusColors[status] || statusColors.neutral}`}>
        {value}
        {unit && <span className="text-sm font-normal text-slate-400 ml-1">{unit}</span>}
      </p>
      {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
    </div>
  );
};

export const MonitorDashboard = () => {
  const [metrics, setMetrics] = useState(null);
  const [kbStats, setKbStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastRefresh, setLastRefresh] = useState(null);
  // 滑动窗口：最近 30 次查询的延迟，前端累积
  const latencyWindow = useRef([]);
  const requestController = useRef(null);

  const fetchAll = async () => {
    requestController.current?.abort();
    const controller = new AbortController();
    requestController.current = controller;
    setLoading(true);
    setError(null);
    try {
      const [mRes, kRes] = await Promise.all([
        fetch(`${API_BASE}/api/metrics`, { signal: controller.signal }),
        fetch(`${API_BASE}/api/kb_stats`, { signal: controller.signal }),
      ]);
      if (!mRes.ok) throw new Error(`metrics ${mRes.status}`);
      const m = await mRes.json();
      const k = kRes.ok ? await kRes.json() : null;
      if (controller.signal.aborted) return;
      setMetrics(m);
      setKbStats(k);
      setLastRefresh(new Date());
      // 追加 avg_latency_ms 到滑动窗口
      if (m?.avg_latency_ms > 0) {
        latencyWindow.current = [...latencyWindow.current, Math.round(m.avg_latency_ms)].slice(-30);
      }
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message);
    } finally {
      if (requestController.current === controller) setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') fetchAll();
    }, 30000);
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') fetchAll();
    };
    document.addEventListener('visibilitychange', refreshWhenVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', refreshWhenVisible);
      requestController.current?.abort();
    };
  }, []);

  const fmtTime = (d) => d ? d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—';
  const fmtPct = (v) => v != null ? `${(v * 100).toFixed(1)}%` : '—';
  const fmtMs = (v) => v != null ? `${Math.round(v)}` : '—';

  const p95Status = (v) => !v ? 'neutral' : v > 10000 ? 'bad' : v > 5000 ? 'warn' : 'good';
  const srStatus = (v) => !v ? 'neutral' : v > 0.95 ? 'good' : v > 0.85 ? 'warn' : 'bad';

  // 简单折线图（纯 SVG）
  const LatencySparkline = ({ data }) => {
    if (!data || data.length < 2) return <p className="text-xs text-slate-400 mt-2">数据积累中…</p>;
    const max = Math.max(...data, 1);
    const W = 300, H = 48;
    const pts = data.map((v, i) => `${(i / (data.length - 1)) * W},${H - (v / max) * H}`).join(' ');
    return (
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-12 mt-2" preserveAspectRatio="none">
        <polyline points={pts} fill="none" stroke="#3b82f6" strokeWidth="2" strokeLinejoin="round" />
      </svg>
    );
  };

  if (error) return (
    <div className="h-full flex items-center justify-center p-8">
      <div className="text-center">
        <AlertCircle size={40} className="text-red-400 mx-auto mb-3" />
        <p className="text-slate-600 font-medium">服务暂时不可用</p>
        <p className="text-xs text-slate-400 mt-1">{error}</p>
        <button onClick={fetchAll} className="mt-4 px-4 py-2 bg-blue-600 text-white text-sm rounded-lg">重试</button>
      </div>
    </div>
  );

  return (
    <div className="h-full overflow-y-auto p-4 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        {/* 标题栏 */}
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
              <TrendingUp className="text-blue-600" /> 系统监控
            </h2>
            <p className="text-slate-400 text-xs mt-0.5">
              最后刷新：{fmtTime(lastRefresh)}（每 10s 自动刷新）
            </p>
          </div>
          <button
            onClick={fetchAll}
            disabled={loading}
            className="p-2 rounded-lg border border-slate-200 hover:bg-slate-50 transition-colors disabled:opacity-50"
          >
            <RefreshCw size={16} className={`text-slate-500 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* KPI 卡片行 */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <KpiCard
            label="总查询量"
            value={metrics?.total_queries ?? '—'}
            status="neutral"
            sub={`成功 ${metrics?.successful_queries ?? 0} · 拒绝 ${metrics?.rejected_queries ?? 0}`}
          />
          <KpiCard
            label="成功率"
            value={fmtPct(metrics?.success_rate)}
            status={srStatus(metrics?.success_rate)}
            sub={`错误率 ${fmtPct(metrics?.error_rate)}`}
          />
          <KpiCard
            label="P95 延迟"
            value={fmtMs(metrics?.p95_latency_ms)}
            unit="ms"
            status={p95Status(metrics?.p95_latency_ms)}
            sub={`均值 ${fmtMs(metrics?.avg_latency_ms)}ms`}
          />
          <KpiCard
            label="拒绝率"
            value={fmtPct(metrics?.rejection_rate)}
            status={metrics?.rejection_rate > 0.3 ? 'warn' : 'good'}
            sub="安全过滤生效比例"
          />
        </div>

        {/* 延迟折线 + 查询分布 */}
        <div className="grid md:grid-cols-2 gap-4">
          <div className="bg-white rounded-2xl p-5 border border-slate-100 shadow-sm">
            <p className="text-sm font-semibold text-slate-700 flex items-center gap-2">
              <Clock size={14} className="text-blue-500" /> 平均延迟趋势
            </p>
            <LatencySparkline data={latencyWindow.current} />
            <p className="text-[10px] text-slate-400 mt-1">近 {latencyWindow.current.length} 次轮询均值（ms）</p>
          </div>

          <div className="bg-white rounded-2xl p-5 border border-slate-100 shadow-sm">
            <p className="text-sm font-semibold text-slate-700 flex items-center gap-2 mb-4">
              <CheckCircle2 size={14} className="text-emerald-500" /> 查询结果分布
            </p>
            {metrics ? (
              <div className="space-y-3">
                {[
                  { label: '成功', count: metrics.successful_queries, color: 'bg-emerald-400' },
                  { label: '拒绝', count: metrics.rejected_queries, color: 'bg-amber-400' },
                  { label: '失败', count: metrics.failed_queries, color: 'bg-red-400' },
                ].map(({ label, count, color }) => {
                  const total = metrics.total_queries || 1;
                  return (
                    <div key={label} className="flex items-center gap-3 text-sm">
                      <span className="w-8 text-right text-xs text-slate-500">{label}</span>
                      <div className="flex-1 bg-slate-100 rounded-full h-2">
                        <div
                          className={`h-2 rounded-full ${color}`}
                          style={{ width: `${Math.max((count / total) * 100, 0)}%` }}
                        />
                      </div>
                      <span className="text-xs text-slate-500 w-8 text-right">{count}</span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-slate-400">暂无数据</p>
            )}
          </div>
        </div>

        {/* 知识库状态 */}
        <div className="bg-white rounded-2xl p-5 border border-slate-100 shadow-sm">
          <p className="text-sm font-semibold text-slate-700 flex items-center gap-2 mb-4">
            <Database size={14} className="text-blue-500" /> 知识库状态
          </p>
          {kbStats ? (
            <div className="grid grid-cols-3 gap-6">
              {[
                { label: '政策文件', value: kbStats.total_documents ?? (kbStats.documents_list?.length ?? '—'), unit: '份' },
                { label: '文本块', value: kbStats.total_chunks ?? '—', unit: '块' },
                { label: '向量索引', value: kbStats.total_vectors ?? kbStats.total_chunks ?? '—', unit: '条' },
              ].map(({ label, value, unit }) => (
                <div key={label} className="text-center">
                  <p className="text-2xl font-extrabold text-slate-800">{value}<span className="text-sm font-normal text-slate-400 ml-1">{unit}</span></p>
                  <p className="text-xs text-slate-400 mt-1">{label}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400">加载中…</p>
          )}
        </div>

        {/* 服务健康 */}
        <div className="bg-white rounded-2xl p-5 border border-slate-100 shadow-sm">
          <p className="text-sm font-semibold text-slate-700 flex items-center gap-2 mb-3">
            <Zap size={14} className="text-orange-500" /> 服务健康
          </p>
          <div className="flex items-center gap-3">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500"></span>
            </span>
            <span className="text-sm text-slate-600">后端服务运行中</span>
            {metrics && (
              <span className="text-xs text-slate-400 ml-auto font-mono">
                sessions={metrics.sessions ?? metrics.total_queries ?? '—'}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
