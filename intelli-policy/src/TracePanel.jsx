import React, { useState } from 'react';
import { ChevronRight } from 'lucide-react';

const NODE_LABELS = {
  intent: '意图识别',
  rewrite: '查询改写',
  retrieve: '混合检索',
  tool: '工具调用',
  plan: '任务规划',
  execute_subtask: '并行执行',
  synthesize: '结果合成',
  generate: '答案生成',
  format: '格式化',
  fallback: '兜底处理',
  memory: '记忆更新',
};

const NODE_COLORS = {
  intent: 'bg-violet-400',
  rewrite: 'bg-sky-400',
  retrieve: 'bg-blue-500',
  tool: 'bg-orange-400',
  plan: 'bg-indigo-400',
  execute_subtask: 'bg-indigo-500',
  synthesize: 'bg-indigo-600',
  generate: 'bg-emerald-500',
  format: 'bg-slate-400',
  fallback: 'bg-amber-400',
  memory: 'bg-slate-400',
};

export const TracePanel = ({ nodePath = [], timings = {}, cost }) => {
  const [open, setOpen] = useState(false);
  if (!nodePath || nodePath.length === 0) return null;

  // 只统计主链路耗时，排除 subtasks_sum_ms
  const TIMING_KEYS = new Set([
    'intent_ms', 'rewrite_ms', 'retrieval_ms', 'tool_ms',
    'plan_ms', 'subtasks_parallel_ms', 'synthesize_ms', 'generate_ms',
  ]);
  const totalMs = Object.entries(timings)
    .filter(([k]) => TIMING_KEYS.has(k))
    .reduce((sum, [, v]) => sum + (typeof v === 'number' ? v : 0), 0);

  // timings key 和 nodePath 的映射（节点名 → timing key）
  const NODE_TIMING_KEY = {
    intent: 'intent_ms',
    rewrite: 'rewrite_ms',
    retrieve: 'retrieval_ms',
    tool: 'tool_ms',
    plan: 'plan_ms',
    execute_subtask: 'subtasks_parallel_ms',
    synthesize: 'synthesize_ms',
    generate: 'generate_ms',
    format: null,
    fallback: null,
    memory: null,
  };

  return (
    <div className="mt-3 border-t border-slate-100 pt-2">
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center gap-2 text-[11px] text-slate-400 hover:text-slate-600 w-full text-left transition-colors"
      >
        <span className="font-mono truncate flex-1">
          {nodePath.join(' → ')}
        </span>
        <ChevronRight
          size={12}
          className={`ml-1 flex-shrink-0 transition-transform duration-200 ${open ? 'rotate-90' : ''}`}
        />
      </button>

      {open && (
        <div className="mt-3 space-y-2 animate-fade-in">
          {nodePath.map(node => {
            const timingKey = NODE_TIMING_KEY[node];
            const ms = timingKey ? Math.round(timings[timingKey] || 0) : 0;
            const pct = totalMs > 0 && ms > 0 ? Math.max((ms / totalMs) * 100, 2) : 0;
            const colorClass = NODE_COLORS[node] || 'bg-slate-400';

            return (
              <div key={node} className="flex items-center gap-2 text-xs">
                <span className="w-16 text-right text-slate-500 text-[10px] font-medium flex-shrink-0">
                  {NODE_LABELS[node] || node}
                </span>
                <div className="flex-1 bg-slate-100 rounded-full h-1.5 overflow-hidden">
                  <div
                    className={`h-1.5 rounded-full ${colorClass} transition-all duration-500`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <span className="w-14 text-slate-400 font-mono text-[10px] flex-shrink-0 text-right">
                  {ms > 0 ? `${ms}ms` : '—'}
                </span>
              </div>
            );
          })}

          <div className="mt-2 pt-2 border-t border-slate-100 flex flex-wrap gap-3 text-[10px] text-slate-400">
            {totalMs > 0 && (
              <span>总耗时 <strong className="text-slate-600">{Math.round(totalMs)}ms</strong></span>
            )}
            {cost != null && cost > 0 && (
              <span>成本 <strong className="text-slate-600">¥{cost.toFixed(4)}</strong></span>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
