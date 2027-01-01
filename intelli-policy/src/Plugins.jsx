import React, { useState } from 'react';
import { 
  Sparkles, 
  FileSearch, 
  CheckCircle2, 
  AlertCircle,
  Loader2,
  Info,
  TrendingUp,
  Database,
  GitCompare,
  ShieldCheck
} from 'lucide-react';

/**
 * 插件展示组件 - 前端插件功能集成
 */

// 关键词提取组件
export const KeywordExtractor = ({ text, onResult }) => {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [extractTypes, setExtractTypes] = useState(['keywords', 'amounts', 'dates', 'entities']);
  const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

  const extract = async () => {
    if (!text || !text.trim()) {
      alert('请输入待提取的文本');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/plugins/keyword_extract`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: text,
          extract_types: extractTypes,
          top_k: 10
        })
      });

      if (!response.ok) throw new Error('提取失败');
      const data = await response.json();
      setResult(data);
      if (onResult) onResult(data);
    } catch (error) {
      alert(`提取失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex gap-2 flex-wrap">
        {['keywords', 'amounts', 'dates', 'entities'].map(type => (
          <button
            key={type}
            onClick={() => setExtractTypes(prev => 
              prev.includes(type) ? prev.filter(t => t !== type) : [...prev, type]
            )}
            className={`px-3 py-1.5 text-sm rounded-lg transition-all ${
              extractTypes.includes(type)
                ? 'bg-blue-600 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {type === 'keywords' && '关键词'}
            {type === 'amounts' && '金额'}
            {type === 'dates' && '日期'}
            {type === 'entities' && '实体'}
          </button>
        ))}
      </div>

      <button
        onClick={extract}
        disabled={loading || !text}
        className="w-full py-3 bg-blue-600 text-white rounded-xl font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <Loader2 className="animate-spin" size={20} />
            提取中...
          </>
        ) : (
          <>
            <FileSearch size={20} />
            提取关键信息
          </>
        )}
      </button>

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 animate-fade-in">
          <div className="flex items-center gap-2 pb-3 border-b border-slate-100">
            <Sparkles className="text-blue-600" size={20} />
            <h4 className="font-bold text-slate-800">提取结果</h4>
          </div>

          {/* 摘要 */}
          {result.summary && (
            <div className="bg-blue-50 rounded-lg p-4 border border-blue-100">
              <p className="text-sm text-blue-800">{result.summary}</p>
            </div>
          )}

          {/* 关键词 */}
          {result.keywords && result.keywords.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-2">关键词</h5>
              <div className="flex flex-wrap gap-2">
                {result.keywords.map((kw, i) => (
                  <span
                    key={i}
                    className={`px-3 py-1.5 rounded-full text-sm ${
                      kw.importance === 'high'
                        ? 'bg-red-100 text-red-700 border border-red-200'
                        : 'bg-slate-100 text-slate-700 border border-slate-200'
                    }`}
                  >
                    {kw.word} <span className="text-xs opacity-70">×{kw.frequency}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* 金额 */}
          {result.amounts && result.amounts.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-2">金额信息</h5>
              <div className="space-y-2">
                {result.amounts.map((amount, i) => (
                  <div key={i} className="flex items-center justify-between bg-slate-50 rounded-lg p-3">
                    <span className="font-medium text-slate-800">{amount.value}</span>
                    <span className="text-xs bg-slate-200 px-2 py-1 rounded text-slate-600">
                      {amount.type}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 日期 */}
          {result.dates && result.dates.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-2">日期信息</h5>
              <div className="flex flex-wrap gap-2">
                {result.dates.map((date, i) => (
                  <span key={i} className="px-3 py-1.5 bg-green-100 text-green-700 rounded-lg text-sm border border-green-200">
                    {date.date}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* 实体 */}
          {result.entities && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-2">实体识别</h5>
              <div className="space-y-2">
                {result.entities.products && result.entities.products.length > 0 && (
                  <div className="flex items-start gap-2">
                    <span className="text-xs text-slate-500 w-16">产品:</span>
                    <div className="flex-1 flex flex-wrap gap-1">
                      {result.entities.products.map((p, i) => (
                        <span key={i} className="px-2 py-1 bg-blue-50 text-blue-700 rounded text-xs">
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                {result.entities.locations && result.entities.locations.length > 0 && (
                  <div className="flex items-start gap-2">
                    <span className="text-xs text-slate-500 w-16">地点:</span>
                    <div className="flex-1 flex flex-wrap gap-1">
                      {result.entities.locations.map((l, i) => (
                        <span key={i} className="px-2 py-1 bg-purple-50 text-purple-700 rounded text-xs">
                          {l}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                {result.entities.organizations && result.entities.organizations.length > 0 && (
                  <div className="flex items-start gap-2">
                    <span className="text-xs text-slate-500 w-16">组织:</span>
                    <div className="flex-1 flex flex-wrap gap-1">
                      {result.entities.organizations.map((o, i) => (
                        <span key={i} className="px-2 py-1 bg-orange-50 text-orange-700 rounded text-xs">
                          {o}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// 政策对比组件
export const PolicyComparator = () => {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [policyA, setPolicyA] = useState({
    name: '合成示例 A',
    content: '合成规则 A：补贴标准为购买金额的10%，单件最高100元。演示日期为2025-01-01。',
    date: '2024-01-01'
  });
  const [policyB, setPolicyB] = useState({
    name: '合成示例 B',
    content: '合成规则 B：补贴标准为购买金额的15%，单件最高150元。演示日期为2025-06-01。另需提供合成回收凭证。',
    date: '2025-01-01'
  });
  const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

  const compare = async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/plugins/policy_compare`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          policies: [policyA, policyB],
          comparison_type: 'summary'
        })
      });

      if (!response.ok) throw new Error('对比失败');
      const data = await response.json();
      setResult(data);
    } catch (error) {
      alert(`对比失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">当前为本机文本差异演示；示例内容是合成数据，结果不构成政策事实或资格判断。</p>
      <div className="grid md:grid-cols-2 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <h5 className="font-bold text-slate-700 mb-3">政策 A</h5>
          <input
            type="text"
            value={policyA.name}
            onChange={e => setPolicyA({...policyA, name: e.target.value})}
            placeholder="政策名称"
            className="w-full mb-2 px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
          />
          <textarea
            value={policyA.content}
            onChange={e => setPolicyA({...policyA, content: e.target.value})}
            placeholder="政策内容"
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
            rows={4}
          />
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <h5 className="font-bold text-slate-700 mb-3">政策 B</h5>
          <input
            type="text"
            value={policyB.name}
            onChange={e => setPolicyB({...policyB, name: e.target.value})}
            placeholder="政策名称"
            className="w-full mb-2 px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
          />
          <textarea
            value={policyB.content}
            onChange={e => setPolicyB({...policyB, content: e.target.value})}
            placeholder="政策内容"
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
            rows={4}
          />
        </div>
      </div>

      <button
        onClick={compare}
        disabled={loading}
        className="w-full py-3 bg-indigo-600 text-white rounded-xl font-medium hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <Loader2 className="animate-spin" size={20} />
            对比中...
          </>
        ) : (
          <>
            <GitCompare size={20} />
            开始对比
          </>
        )}
      </button>

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 animate-fade-in">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <div className="flex items-center gap-2">
              <GitCompare className="text-indigo-600" size={20} />
              <h4 className="font-bold text-slate-800">对比结果</h4>
            </div>
            <span className="px-3 py-1 bg-blue-100 text-blue-700 rounded-full text-sm font-bold">
              相似度 {(result.similarity_score * 100).toFixed(1)}%
            </span>
          </div>

          {/* 结论 */}
          {result.comparison_result && (
            <div className="bg-indigo-50 rounded-lg p-4 border border-indigo-100">
              <p className="text-sm font-medium text-indigo-800">
                {result.comparison_result.conclusion}
              </p>
            </div>
          )}

          {/* 关键差异 */}
          {result.key_differences && result.key_differences.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-3">关键差异</h5>
              <div className="space-y-2">
                {result.key_differences.map((diff, i) => (
                  <div
                    key={i}
                    className={`p-4 rounded-lg border ${
                      diff.impact === 'high'
                        ? 'bg-red-50 border-red-200'
                        : 'bg-yellow-50 border-yellow-200'
                    }`}
                  >
                    <div className="flex items-start justify-between mb-2">
                      <span className="font-bold text-sm text-slate-800">{diff.type}</span>
                      <span className={`text-xs px-2 py-1 rounded ${
                        diff.impact === 'high'
                          ? 'bg-red-100 text-red-700'
                          : 'bg-yellow-100 text-yellow-700'
                      }`}>
                        {diff.impact === 'high' ? '高影响' : '中影响'}
                      </span>
                    </div>
                    {diff.before && (
                      <div className="text-xs text-slate-600 space-y-1">
                        <div>变更前: {JSON.stringify(diff.before)}</div>
                        <div>变更后: {JSON.stringify(diff.after)}</div>
                      </div>
                    )}
                    {diff.items && (
                      <div className="text-xs text-slate-600">
                        {diff.items.join('、')}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 建议 */}
          {result.recommendations && result.recommendations.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-3">建议</h5>
              <div className="space-y-2">
                {result.recommendations.map((rec, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <CheckCircle2 className="text-green-600 flex-shrink-0 mt-0.5" size={16} />
                    <p className="text-sm text-slate-700">{rec}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// 数据验证组件
export const DataValidator = () => {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [formData, setFormData] = useState({
    amount: '5000',
    phone: '13800138000',
    date: '2025-12-31'
  });
  const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

  const validate = async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/plugins/data_validate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          data: {
            amount: parseFloat(formData.amount),
            phone: formData.phone,
            date: formData.date
          },
          validation_type: 'user_input',
          strict_mode: false
        })
      });

      if (!response.ok) throw new Error('验证失败');
      const data = await response.json();
      setResult(data);
    } catch (error) {
      alert(`验证失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">金额</label>
          <input
            type="number"
            value={formData.amount}
            onChange={e => setFormData({...formData, amount: e.target.value})}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
            placeholder="请输入金额"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">手机号</label>
          <input
            type="text"
            value={formData.phone}
            onChange={e => setFormData({...formData, phone: e.target.value})}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
            placeholder="请输入手机号"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">日期</label>
          <input
            type="date"
            value={formData.date}
            onChange={e => setFormData({...formData, date: e.target.value})}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
          />
        </div>
      </div>

      <button
        onClick={validate}
        disabled={loading}
        className="w-full py-3 bg-green-600 text-white rounded-xl font-medium hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <Loader2 className="animate-spin" size={20} />
            验证中...
          </>
        ) : (
          <>
            <ShieldCheck size={20} />
            验证数据
          </>
        )}
      </button>

      {result && (
        <div className={`rounded-xl border p-6 space-y-4 animate-fade-in ${
          result.is_valid
            ? 'bg-green-50 border-green-200'
            : 'bg-red-50 border-red-200'
        }`}>
          <div className="flex items-center gap-2">
            {result.is_valid ? (
              <>
                <CheckCircle2 className="text-green-600" size={24} />
                <h4 className="font-bold text-green-800">验证通过</h4>
              </>
            ) : (
              <>
                <AlertCircle className="text-red-600" size={24} />
                <h4 className="font-bold text-red-800">验证失败</h4>
              </>
            )}
          </div>

          {result.errors && result.errors.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-red-700 mb-2">错误</h5>
              <div className="space-y-1">
                {result.errors.map((error, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <AlertCircle className="text-red-600 flex-shrink-0 mt-0.5" size={16} />
                    <p className="text-sm text-red-700">{error}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.warnings && result.warnings.length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-yellow-700 mb-2">警告</h5>
              <div className="space-y-1">
                {result.warnings.map((warning, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <Info className="text-yellow-600 flex-shrink-0 mt-0.5" size={16} />
                    <p className="text-sm text-yellow-700">{warning}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.validated_data && Object.keys(result.validated_data).length > 0 && (
            <div>
              <h5 className="text-sm font-bold text-slate-700 mb-2">验证后数据</h5>
              <div className="bg-white rounded-lg p-3 border border-slate-200">
                <pre className="text-xs text-slate-600 overflow-x-auto">
                  {JSON.stringify(result.validated_data, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
