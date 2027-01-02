const PREFIX='wzj-assist-confirm-v1:';
const STATES=new Set(['pending','settled','blocked']);
export function browserAssistStorage(){try{return window.sessionStorage}catch{return null}}
export function readAssistMark(storage,key){
 try{if(!storage||!key)return 'unavailable';const value=storage.getItem(PREFIX+key);return value===null?'none':STATES.has(value)?value:'unavailable'}catch{return 'unavailable'}
}
export function writeAssistMark(storage,key,state){
 try{if(!storage||!key||!STATES.has(state))return false;storage.setItem(PREFIX+key,state);return readAssistMark(storage,key)===state}catch{return false}
}
export function clearUnusedMark(storage,key){
 try{if(!storage||!key)return false;storage.removeItem(PREFIX+key);return readAssistMark(storage,key)==='none'}catch{return false}
}
