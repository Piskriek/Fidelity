// The host owns a finite scenario. No camera frames, DOM, I/O, timers or model calls.
import {project} from '../r752/perspective.mjs';

export const residents = Object.freeze(['gert','lerato']);
export const screen = Object.freeze({x:1.34,y:-0.8,z:1.12,w:1.48,d:0.36,h:2.24});
const rad = Math.PI / 180;
const fovY = 60, fovX = 2*Math.atan(16/9*Math.tan(fovY*rad/2))/rad;
const cap = 1_000_000;
export function eye(body) {
  return {x:body.x,y:body.y,z:1.55,yaw:body.yaw,pitch:-10,fovX,fovY,limit:25};
}

// A closed box blocks the segment even at the exact edge.
export function blocked(a,b) {
  let enter = 0, leave = 1;
  for(const [axis,size] of [['x','w'],['y','d'],['z','h']]) {
    const v = a?.[axis], end = b?.[axis], delta = end-v;
    if(![v,end,delta].every(Number.isFinite)) return true;
    const min = screen[axis]-screen[size]/2, max = screen[axis]+screen[size]/2;
    if(delta===0) {
      if(v<min || v>max) return false;
      continue;
    }
    const t1=(min-v)/delta, t2=(max-v)/delta;
    enter=Math.max(enter,Math.min(t1,t2));
    leave=Math.min(leave,Math.max(t1,t2));
    if(enter>leave) return false;
  }
  return true;
}

// Trusted host only. Faces and gestures are represented by one anchor per actor.
function inspect(world,id) {
  const cam=eye(world.bodies[id]), visible=[];
  for(const [other,body] of Object.entries(world.bodies)) {
    if(id===other) continue;
    const target=eye(body);
    const p=project(cam,target,!world.shut || !blocked(cam,target));
    if(p) visible.push({id:other,pose:body.pose,rightCm:Math.round(100*p.right),
      upCm:Math.round(100*p.up),forwardCm:Math.round(100*p.forward)});
  }
  return visible;
}

// A reference journal for headless tests. A host can supply a dedicated journal per seat.
export function pocket() {
  let last=0, prior=0;
  return {
    record(day) { prior=last; last=day; },
    recalls(day) { return last===day || prior===day; },
  };
}

function respond({sight,yesterday}) {
  const player=sight.find(v=>v.id==='player');
  if(player?.pose==='wave') return 'return';
  if(player?.pose==='arrive' && yesterday) return 'welcome';
  if(sight.some(v=>v.id!=='player' && v.pose==='return')) return 'nod';
  return 'rest';
}

export function green(makeJournal=pocket) {
  const books=Object.fromEntries(residents.map(id=>[id,makeJournal(id)]));
  if(books.gert===books.lerato) throw new Error('Shared journal');
  const world={tick:0,day:1,shut:true,bodies:{
    player:{x:0,y:-2.6,yaw:0,pose:'rest'},
    gert:{x:-3,y:1,yaw:124,pose:'rest'},
    lerato:{x:3,y:1,yaw:236,pose:'rest'}
  }};
  const input=id=>({sight:inspect(world,id),yesterday:world.day>1 && books[id].recalls(world.day-1)});
  // Return detached host snapshots. The observer can inspect both seats. No agent receives this.
  function read() {
    return {...world,bodies:structuredClone(world.bodies),
      seats:Object.fromEntries(residents.map(id=>[id,{...input(id),today:books[id].recalls(world.day)}]))};
  }
  function reply() {
    // Read both before applying either. A nod can never trigger another wave.
    const actions=residents.map(id=>world.bodies[id].pose==='rest' ? respond(input(id)) : null);
    world.tick++;
    residents.forEach((id,i)=>{
      if(actions[i]===null) return;
      world.bodies[id].pose=actions[i];
      if(actions[i]==='return' && !books[id].recalls(world.day)) books[id].record(world.day);
    });
  }
  function act(command) {
    const length=command==='wave'?3:command==='day'?2:1;
    if(!['screen','turn','wave','day'].includes(command) || world.tick+length>cap)
      throw new RangeError('Invalid command or full session');
    world.tick++;
    for(const body of Object.values(world.bodies)) body.pose='rest';
    if(command==='screen') world.shut=!world.shut;
    if(command==='turn') world.bodies.lerato.yaw=world.bodies.lerato.yaw===0?236:0;
    if(command==='day') {
      world.day++;
      world.bodies.player.pose='arrive';
    }
    if(command==='wave') world.bodies.player.pose='wave';
    const frames=[read()];
    if(command==='wave' || command==='day') {
      reply();
      frames.push(read());
    }
    if(command==='wave') {
      reply();
      frames.push(read());
    }
    return frames;
  }
  return {read,act};
}
