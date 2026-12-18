// Post-trial host policy for explicit buttons. This is not an intent classifier.
// The owner holds both the ticket and the local response. Models can only suggest a label.
import {makeGuide} from './gate.mjs';

export function makeCompanion(){
  const guard=makeGuide();
  let active=null;
  function cancel(){
    active=null;
    guard.cancel();
  }
  function select(command){
    cancel();
    const ticket=guard.choose(command);
    active=ticket;
    return proposal=>{
      if(ticket!==active)return null;
      active=null;
      const allowed=guard.answer(ticket,proposal);
      return {action:allowed??command,source:allowed===null?'local':'matched'};
    };
  }
  return Object.freeze({select,cancel});
}
