/** Bounded local consultation request; no automatic retry or provider calls. */
export const ANSWER_TIMEOUT_MS=8000;
export const RECOVERY_MESSAGES={
 network:'本机答复服务暂不可用：暂时无法连接本机咨询服务。请确认问政济南本地服务已启动，然后重试；问题和条件已保留。',
 http:'本机服务暂未完成本轮咨询。请稍后重试；若持续失败，请检查本地服务是否正常运行。',
 malformed:'本机返回了无法读取的答复。本轮未采信旧结果，请重试咨询。',
 timeout:'本机咨询超过等待时间，已停止等待。请检查本地服务是否正常，再重试；不会自动重复发送。',
 cancelled:'已停止等待本轮咨询。问题和条件已保留，你可以重试或修改问题。',
};
class AnswerRequestError extends Error{constructor(kind){super(RECOVERY_MESSAGES[kind]);this.kind=kind}}
export async function requestAnswer(url,payload,{controller=new AbortController(),timeoutMs=ANSWER_TIMEOUT_MS,fetchImpl=globalThis.fetch}={}){
 let timedOut=false,removeAbort=()=>{};
 const aborted=new Promise((_,reject)=>{
  const onAbort=()=>reject(new AnswerRequestError(timedOut?'timeout':'cancelled'));
  controller.signal.addEventListener('abort',onAbort,{once:true});
  removeAbort=()=>controller.signal.removeEventListener('abort',onAbort);
  if(controller.signal.aborted)onAbort();
 });
 const timer=setTimeout(()=>{timedOut=true;controller.abort()},timeoutMs);
 const run=async()=>{
  let response;
  try{response=await fetchImpl(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:controller.signal})}
  catch{throw new AnswerRequestError(controller.signal.aborted?(timedOut?'timeout':'cancelled'):'network')}
  if(!response.ok)throw new AnswerRequestError('http');
  try{return await response.json()}catch{throw new AnswerRequestError('malformed')}
 };
 try{return await Promise.race([run(),aborted])}
 finally{clearTimeout(timer);removeAbort()}
}
