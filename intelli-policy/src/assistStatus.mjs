const LEDGER = {
 pending_settlement:['有请求尚未结算','请先核对服务端账本，不再发起模型请求。本地政策答复仍可使用。'],
 stopped:['在线辅助已安全暂停','此前请求未通过检查。请先由服务管理者核查，勿重复发送。'],
 budget:['在线辅助预算已用完','可以继续查看本地政策和办理依据；不会追加付费。'],
 ledger_unavailable:['预算记录暂不可核对','为避免重复费用，本轮不发送。请由服务管理者检查账本。']
};
const stateCopy={
 disabled:['本地咨询 · 在线辅助未启用','直接咨询即可。只有本机拥有者明确配置后，才能预览并逐次确认在线辅助。'],
 invalid_config:['在线辅助配置未完成','本地咨询可用；请核对本机开关、模式和独立预算，不需要粘贴密钥。'],
 mock_ready:['本机模拟 · 不联网','可体验预览与确认流程。模拟建议不来自真实在线模型，也不会花费模型费用。'],
 official_configured_unverified:['已配置官方辅助 · 未验证连接','仅代表本机配置通过检查，不证明密钥有效或模型在线。每次仍须预览并明确确认。'],
 frozen_evaluation:['合成评测模式','只对预登记合成问题允许评测，不是普通用户在线服务。']
};
export function assistanceStatus(health){
 if(health?.checking)return {label:'正在检查本机状态…',detail:'只检查本机，不发送模型请求。',tone:'neutral',canPreview:false};
 if(health?.status!=='healthy')return {label:'暂未核实本机服务',detail:'更新本机状态后再查看；不自动发送任何模型请求。',tone:'warn',canPreview:false};
 const a=health?.assistance;const base=stateCopy[a?.state]||['本地咨询 · 辅助状态未核实','本地答复仍可用；没有确认的辅助状态时不发起请求。'];
 const blocked=LEDGER[a?.ledger_state];
 const canPreview=['mock_ready','official_configured_unverified'].includes(a?.state)&&a?.ledger_state==='available'&&health?.mode==='online_assisted';
 return {label:blocked?blocked[0]:base[0],detail:blocked?blocked[1]:base[1],tone:blocked||a?.state==='invalid_config'?'warn':canPreview?'ready':'neutral',canPreview,budget:Number.isInteger(a?.budget_limit_micro_yuan)&&a.budget_limit_micro_yuan>0?a.budget_limit_micro_yuan:null};
}
export function assistedRecovery(code,stage){
 if(LEDGER[code])return {title:LEDGER[code][0],detail:LEDGER[code][1],canPreviewAgain:false};
 if(code==='client_confirmation_unknown')return {title:'本轮确认记录需要核对',detail:'此浏览器会话此前已记录确认，但结果无法核实。可能已产生费用；请先核对服务端账本，不重新发起。',canPreviewAgain:false};
 if(code==='client_confirmation_settled')return {title:'本轮已有辅助确认记录',detail:'此浏览器会话曾完成本轮确认；为避免重复请求，保留本地政策答复，不再次发送。',canPreviewAgain:false};
 if(code==='client_confirmation_record_unavailable')return {title:'本轮确认记录不可用',detail:'无法安全核对本浏览器会话的确认记录。不会发起新的请求；请继续使用本地答复。',canPreviewAgain:false};
 if(code==='privacy_scope')return {title:'本轮未进入在线预览',detail:'问题可能包含敏感信息或超出安全范围。请删除姓名、电话等内容后重新咨询；本地政策答复仍可查看。',canPreviewAgain:false};
 if(code==='preview_expired_unused')return {title:'本轮预览已失效',detail:'本轮没有进入新的模型请求。可以重新创建本地预览，再自行决定是否发送。',canPreviewAgain:true};
 if(code==='preview_expired')return {title:'本轮票据已失效或无法核实',detail:'该票据可能已使用或服务曾重启。请先核对服务记录，不重新发起模型请求；本地答案仍可查看。',canPreviewAgain:false};
 if(code==='not_configured'&&stage==='preview')return {title:'在线辅助尚未配置',detail:'本轮预览没有发送模型请求。配置恢复后可更新本机状态，再创建预览。',canPreviewAgain:true};
 if(code==='service_unavailable'&&stage==='preview')return {title:'暂时无法创建预览',detail:'预览不发送模型请求。可以重新创建预览，仍需之后明确确认。',canPreviewAgain:true};
 if(code==='service_unavailable')return {title:'本轮确认结果未收到',detail:'可能已经发起请求或产生费用，不能自动重试。请先由服务管理者核对账本；继续使用本地答复。',canPreviewAgain:false};
 if(code==='not_configured'||code==='provider_unavailable'||code==='provider_not_authorized')return {title:'在线辅助尚不可用',detail:'请在本机核对配置或权限；本地答复仍保留，不会自动重试。',canPreviewAgain:false};
 if(code==='prompt_bound')return {title:'本轮预览超出安全范围',detail:'可以将问题写得更简短，再进行新的本地咨询。',canPreviewAgain:false};
 return {title:'本轮在线辅助未通过安全检查',detail:'请求或用量状态需要核查，不自动重发；以下本地政策答复仍可继续使用。',canPreviewAgain:false};
}
export const budgetLabel=n=>Number.isInteger(n)&&n>=0?`\u00a5${(n/1000000).toFixed(6).replace(/0+$/,'').replace(/\.$/,'')}`:'\u672a\u6838\u5b9e';
