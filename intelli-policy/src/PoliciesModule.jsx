import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronRight, FileText } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const POLICY_CATEGORIES = [
  { id: 'all', label: '全部', test: () => true },
  { id: 'appliance', label: '家电', test: (s) => /家电/.test(s) },
  { id: 'digital', label: '手机数码', test: (s) => /手机|平板|智能手表|3C/.test(s) },
  { id: 'car', label: '汽车', test: (s) => /汽车/.test(s) },
  { id: 'ebike', label: '电动自行车', test: (s) => /电动自行车/.test(s) },
  { id: 'coupon', label: '消费券活动', test: (s) => /消费券|泉城购|活动公告/.test(s) },
  { id: 'aging', label: '居家适老化', test: (s) => /适老化/.test(s) },
];

const PoliciesModule = () => {
  const [keyword, setKeyword] = useState('');
  const [allDocs, setAllDocs] = useState([]);        // 全量文档（/api/kb_stats）
  const [searchHits, setSearchHits] = useState(null); // 关键词语义检索命中（/api/policies?q=）
  const [category, setCategory] = useState('all');
  const [loadingPolicies, setLoadingPolicies] = useState(false);
  const [batchInput, setBatchInput] = useState('');
  const [batchResults, setBatchResults] = useState([]);
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchError, setBatchError] = useState('');
  const batchController = useRef(null);
  const [metrics, setMetrics] = useState(null);
  const [searchError, setSearchError] = useState('');
  const searchController = useRef(null);
  const loadController = useRef(null);
  const refreshController = useRef(null);

  const loadAllDocs = useCallback(async (signal) => {
    const response = await fetch(`${API_BASE}/api/kb_stats`, { signal });
    if (!response.ok) throw new Error(`读取政策库失败（${response.status}）`);
    const data = await response.json();
    return Array.isArray(data.documents_list) ? data.documents_list : [];
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadController.current = controller;
    fetch(`${API_BASE}/api/metrics`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`读取系统指标失败（${response.status}）`);
        return response.json();
      })
      .then((data) => {
        if (!controller.signal.aborted) setMetrics(data);
      })
      .catch((error) => {
        if (!controller.signal.aborted && error.name !== 'AbortError' &&
            !searchController.current && !refreshController.current) {
          setSearchError(error.message || '读取系统指标失败');
        }
      });
    loadAllDocs(controller.signal)
      .then((documents) => {
        if (!controller.signal.aborted) setAllDocs(documents);
      })
      .catch((error) => {
        if (!controller.signal.aborted && error.name !== 'AbortError' &&
            !searchController.current && !refreshController.current) {
          setSearchError(error.message || '读取政策库失败');
        }
      });
    return () => {
      searchController.current?.abort();
      searchController.current = null;
      controller.abort();
      batchController.current?.abort();
      batchController.current = null;
      if (loadController.current === controller) loadController.current = null;
      refreshController.current?.abort();
      refreshController.current = null;
    };
  }, [loadAllDocs]);

  const runSearch = () => {
    if (!keyword.trim()) {
      searchController.current?.abort();
      searchController.current = null;
      refreshController.current?.abort();
      refreshController.current = null;
      setLoadingPolicies(false);
      setSearchHits(null);
      setSearchError('');
      return;
    }
    searchController.current?.abort();
    refreshController.current?.abort();
    refreshController.current = null;
    const controller = new AbortController();
    searchController.current = controller;
    setSearchError('');
    setLoadingPolicies(true);
    fetch(`${API_BASE}/api/policies?q=${encodeURIComponent(keyword.trim())}&top_k=10`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(`搜索失败（${response.status}）`);
        return response.json();
      })
      .then((data) => {
        if (searchController.current === controller && !controller.signal.aborted) {
          setSearchHits(Array.isArray(data.policies) ? data.policies : []);
        }
      })
      .catch((error) => {
        if (searchController.current === controller && !controller.signal.aborted && error.name !== 'AbortError') {
          setSearchHits([]);
          setSearchError(error.message || '搜索失败，请稍后重试');
        }
      })
      .finally(() => {
        if (searchController.current === controller) setLoadingPolicies(false);
      });
  };

  const refreshKb = () => {
    if (refreshController.current) return;
    searchController.current?.abort();
    searchController.current = null;
    loadController.current?.abort();
    loadController.current = null;
    const controller = new AbortController();
    refreshController.current = controller;
    setLoadingPolicies(true);
    setSearchError('');
    setSearchHits(null);
    fetch(`${API_BASE}/api/sync_policies`, { method: 'POST', signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`刷新失败（${response.status}）`);
        return loadAllDocs(controller.signal);
      })
      .then((documents) => {
        if (refreshController.current === controller && !controller.signal.aborted) setAllDocs(documents);
      })
      .catch((error) => {
        if (error.name !== 'AbortError' && refreshController.current === controller) {
          setSearchError(error.message || '刷新政策库失败');
        }
      })
      .finally(() => {
        if (refreshController.current === controller) {
          refreshController.current = null;
          setLoadingPolicies(false);
        }
      });
  };

  // 当前展示数据：有关键词搜索结果时展示搜索命中，否则展示全量文档按类别过滤
  const filterFn = (POLICY_CATEGORIES.find(c => c.id === category) || POLICY_CATEGORIES[0]).test;
  const displayed = searchHits !== null
    ? searchHits.filter(s => filterFn(s.source || ''))
    : allDocs
        .filter(d => filterFn(d.source || ''))
        .map(d => ({ source: d.source, snippet: '', similarity: null }));

  return (
    <div className="h-full overflow-y-auto p-4 md:p-8">
      <div className="max-w-5xl mx-auto bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <div className="p-6 md:p-8 border-b border-slate-100">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 mb-6">
            <div>
              <h2 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
                <FileText className="text-blue-600" /> 政策文件库
              </h2>
              <p className="text-slate-500 text-sm mt-1">已接入 {allDocs.length} 份济南市以旧换新政策文件</p>
            </div>
            <div className="relative w-full md:w-72">
              <input
                type="text"
                aria-label="检索政策关键词" placeholder="输入关键词检索政策..."
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) runSearch(); }}
                className="w-full pl-3 pr-28 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white transition-all"
              />
              <button
                onClick={refreshKb}
                className="absolute right-20 top-1.5 px-3 py-1.5 text-xs rounded-lg bg-slate-200 text-slate-700 hover:bg-blue-50 hover:text-blue-600 border border-slate-300 transition-colors"
              >刷新</button>
              <button
                onClick={runSearch}
                className="absolute right-2 top-1.5 px-3 py-1.5 text-xs rounded-lg bg-slate-800 text-white hover:bg-blue-600 transition-colors"
              >搜索</button>
            </div>
          </div>

          <div className="mt-4 grid md:grid-cols-2 gap-4">
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-bold text-slate-400 uppercase mb-2 tracking-wider">批量咨询</p>
              <textarea
                value={batchInput}
                onChange={(e) => setBatchInput(e.target.value)}
                aria-label="批量咨询问题，每行一个" placeholder="每行一个问题..."
                className="w-full bg-white border border-slate-200 rounded-lg p-3 text-sm text-slate-700"
                rows={3}
              />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button
                  onClick={() => {
                    const questions = batchInput.split(/\n+/).map(s => s.trim()).filter(Boolean);
                    if (!questions.length || batchController.current) return;
                    const controller = new AbortController();
                    batchController.current = controller;
                    setBatchLoading(true);
                    setBatchError('');
                    fetch(`${API_BASE}/api/batch_query`, {
                      method: 'POST',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ questions }),
                      signal: controller.signal
                    }).then(async (res) => {
                      if (!res.ok) throw new Error('批量咨询失败，请稍后重试');
                      const data = await res.json();
                      if (batchController.current === controller) {
                        setBatchResults(Array.isArray(data.results) ? data.results : []);
                      }
                    }).catch((error) => {
                      if (batchController.current === controller && error.name !== 'AbortError') {
                        setBatchError(error.message);
                      }
                    }).finally(() => {
                      if (batchController.current === controller) {
                        batchController.current = null;
                        setBatchLoading(false);
                      }
                    });
                  }}
                  className="px-3 py-1.5 text-xs rounded-lg bg-slate-800 text-white hover:bg-blue-600 transition-colors"
                 disabled={batchLoading || !batchInput.trim()}>{batchLoading ? '咨询中…' : '批量咨询'}</button>
                <span role="status" className="text-xs text-slate-400">共 {batchResults.length} 条结果</span>{batchError && <p role="alert" className="w-full text-sm text-red-600">{batchError}</p>}
              </div>
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-bold text-slate-400 uppercase mb-2 tracking-wider">系统指标</p>
              <div className="text-xs text-slate-600 space-y-1">
                <div>会话数: {metrics?.sessions ?? '-'}</div>
                <div>平均延迟(ms): {metrics?.avg_latency_ms != null ? Math.round(metrics.avg_latency_ms) : '-'}</div>
                <div>错误率: {metrics?.error_rate != null ? `${(metrics.error_rate * 100).toFixed(1)}%` : '-'}</div>
              </div>
            </div>
          </div>

          {/* 标签过滤器（真实过滤） */}
          <div className="flex flex-wrap gap-2 mt-4">
            {POLICY_CATEGORIES.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setCategory(tab.id)}
                className={`px-4 py-1.5 rounded-full text-xs font-medium transition-colors ${
                  category === tab.id ? 'bg-slate-800 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
            {searchHits !== null && (
              <button
                onClick={() => {
                  searchController.current?.abort();
                  searchController.current = null;
                  refreshController.current?.abort();
                  refreshController.current = null;
                  setLoadingPolicies(false);
                  setSearchHits(null);
                  setSearchError('');
                  setKeyword('');
                }}
                className="px-4 py-1.5 rounded-full text-xs font-medium bg-blue-50 text-blue-600 hover:bg-blue-100 transition-colors"
              >
                清除搜索（{searchHits.length} 条命中）
              </button>
            )}
          </div>
          {searchError && <p className="mt-3 text-sm text-red-600" role="alert">{searchError}</p>}
        </div>

        {batchResults.length > 0 && (
          <div className="p-6 border-b border-slate-100">
            <h4 className="text-sm font-bold text-slate-700 mb-3">批量咨询结果</h4>
            <div className="space-y-3">
              {batchResults.map((r, i) => (
                <div key={i} className="p-4 rounded-xl bg-white border border-slate-100">
                  <div className="text-sm font-bold text-slate-800">Q{i + 1}: {r.question}</div>
                  <div className="mt-2 text-sm text-slate-700 whitespace-pre-wrap">{r.answer}</div>
                </div>
              ))}
            </div>
          </div>
        )}
        <div className="divide-y divide-slate-50">
          {displayed.length === 0 ? (
            <div className="p-6 text-sm text-slate-500">
              {loadingPolicies ? '加载中...' : '暂无匹配的政策文件。'}
            </div>
          ) : (
            displayed.map((s, i) => (
              <div key={i} className="p-6 hover:bg-blue-50/30 transition-all cursor-pointer group flex items-start gap-4">
                <div className="mt-1">
                  <div className="w-10 h-10 rounded-lg flex items-center justify-center text-xs font-bold bg-blue-50 text-blue-600">
                    文档
                  </div>
                </div>
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="font-bold text-slate-700 text-base group-hover:text-blue-600 transition-colors">
                      {s.source}
                    </h3>
                    {s.similarity != null && (
                      <span className="px-2 py-0.5 bg-green-100 text-green-700 text-[10px] font-bold rounded">
                        相关度 {Math.round((s.similarity || 0) * 1000) / 10}%
                      </span>
                    )}
                  </div>
                  {s.snippet && (
                    <p className="text-xs text-slate-500 mt-1 line-clamp-3">{s.snippet}</p>
                  )}
                </div>
                <div className="self-center opacity-0 group-hover:opacity-100 transition-opacity transform translate-x-[-10px] group-hover:translate-x-0">
                  <ChevronRight size={20} className="text-blue-400" />
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

export default PoliciesModule;

