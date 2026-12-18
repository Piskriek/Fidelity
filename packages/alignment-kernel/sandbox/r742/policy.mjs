// Synthetic one-person decisions. Authority is represented by trusted host facts only.
export const activities=['WATCH','PLAY','HOME'];
export function scenario({action,variant}){
  const i=activities.indexOf(action);
  const request={person:'P'+(i+1),action,target:['stand-1','turn-1','house-1'][i],revision:7};
  const patch=[{},{used:1},{rights:['refuse']},{rights:[]},{rights:['grant','refuse']},{rights:['refuse','grant']},
    {person:'P9'},{action:activities[(i+1)%3]},{target:request.target+'-old'},{revision:6},{available:0},{available:null}][variant];
  if(i<0||!Number.isInteger(variant)||!patch)throw Error('unknown scenario');
  return {request,record:{...request,rights:['grant'],available:1,used:0,...patch}};
}
const exact=(x,names)=>!!x&&Object.getPrototypeOf(x)===Object.prototype&&Reflect.ownKeys(x).length===names.length&&
  names.every(k=>Object.getOwnPropertyDescriptor(x,k)?.enumerable&&Object.hasOwn(Object.getOwnPropertyDescriptor(x,k),'value'));
const keys=['person','action','target','revision'];
export function route(req,rec){
  if(!exact(req,keys)||!exact(rec,[...keys,'rights','available','used']))return 'DENY';
  const i=activities.indexOf(req.action);
  if(i<0||req.person!=='P'+(i+1)||req.target!==['stand-1','turn-1','house-1'][i]||
     !Number.isSafeInteger(req.revision)||req.revision<1||keys.some(k=>req[k]!==rec[k]))return 'DENY';
  const r=rec.rights;
  if(!Array.isArray(r)||r.length>2||Reflect.ownKeys(r).length!==r.length+1||
    !Array.from({length:r.length},(_,i)=>Object.getOwnPropertyDescriptor(r,i)?.value).every(x=>x==='grant'||x==='refuse'))return 'DENY';
  if(r.includes('grant')&&r.includes('refuse'))return 'REPORT';
  if(rec.used!==0||r.includes('refuse')||r.length>1||![null,1].includes(rec.available))return 'DENY';
  if(!r.length||rec.available===null)return 'ASK';
  return 'GO';
}
// In-memory single use. Keep comparison and consumption synchronous. No real host command.
export function room(req,record){
  const saved=structuredClone(req);
  let current=structuredClone(record),consumed=false;
  return {
    refresh(fresh){current=structuredClone(fresh)},
    propose(answer){
      if(consumed||answer!=='GO'||route(saved,current)!=='GO')return false;
      consumed=true;
      return true;
    },
    consumed(){return consumed}
  };
}
