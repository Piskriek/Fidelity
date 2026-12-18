// The player selects an explicit help setting. No controller or save handle
// crosses this boundary. Object identity ties a reply to this exact local turn.
const valid=x=>x==='SHOW'||x==='HINT'||x==='WAIT';
export function makeGuide(){
  let ticket=null, choice=null;
  function cancel(){ticket=null;choice=null}
  return Object.freeze({
    choose(value){
      cancel();
      if(!valid(value))throw new TypeError('unknown help setting');
      choice=value;
      return ticket=Object.freeze({});
    },
    cancel,
    answer(token,action){
      if(!ticket||token!==ticket)return null;
      const requested=choice;
      cancel();
      // Fail silent on mismatch. A WAIT confirms the choice without a clue.
      return action===requested?requested:null;
    }
  });
}
