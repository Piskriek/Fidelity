import * as T from 'three';
import {Batcher} from '@hm/batcher';
import {METRIC_TARGET,deriveBudget,deviceFor,meshPolicyFor} from '@hm/fidelity';
import {materialAt} from '@hm/matstack';
import {ball,get} from '@hm/primitives';
import {screen,eye} from './green.mjs';
import {project} from '../r752/perspective.mjs';

// Only public poses cross into the reconstruction, never a memory or a greeting label.
export function packet(state,seat) {
  const allowed=seat==='all'?Object.keys(state.bodies):state.seats[seat].sight.map(o=>o.id);
  return JSON.stringify({map:'green53',tick:state.tick,shut:state.shut,
    actors:allowed.map(id=>[id,state.bodies[id]]),lens:seat==='all'?null:state.bodies[seat]});
}
function detail(level) {
  const scale=[0.00001,0.005,1][level];
  const s=Object.fromEntries(Object.entries(METRIC_TARGET).map(([k,v])=>[k,scale*v]));
  s.tick=0;
  const budget=deriveBudget(s,deviceFor('low'));
  const mesh=meshPolicyFor(s,budget);
  return {budget,lod:mesh.lod};
}
const surface=(name,colour)=>({name,colour,metal:0,rough:0.8,specular:0.4});
function turf(mix) {
  const sample={name:'grass',paint:['#65a96c','#bbe279'],age:1,base:surface('grass','paint1'),layers:[
    {name:'light',surface:surface('mown','paint2'),mask:{name:'all',balance:0,contrast:0,invert:false,
      inputs:[{kind:'all',blend:'normal',opacity:1,invert:false}]},
      opacity:mix,visible:true,writes:['colour'],heightBlend:0,weathering:false}]};
  const p={uv:[0,0],pos:[0,0,0],normal:[0,1,0],edge:0,cavity:0};
  return new T.Color(...materialAt(sample,p,null,null).colour);
}
const deg=Math.PI/180;
function camera(lens) {
  if(!lens) {
    const cam=new T.PerspectiveCamera(37,16/9,0.05,140);
    cam.position.set(0,5.8,10.3);
    cam.lookAt(0,1.02,0.1);
    return cam;
  }
  const b=EMATRIX_BASES.find(([x,y,yaw])=>lens.x===x && lens.y===y && lens.yaw===yaw);
  if(!b) throw Error('Unexpected observer pose');
  // EMatrix (north,west,up) to Three (east,up,south). Baked by the original Lua BuildCamera.
  const [,,,x,y,z,fx,fy,fz,ux,uy,uz,focal]=b;
  const cam=new T.PerspectiveCamera(2*Math.atan(450/focal)/deg,16/9,0.05,140);
  cam.position.set(-y,z,-x);
  cam.up.set(-uy,uz,-ux);
  cam.lookAt(-y-fy,z+fz,-x-fx);
  return cam;
}

export function createView(canvas) {
  const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,preserveDrawingBuffer:true});
  renderer.setSize(1440,810,false);
  const scene=new T.Scene();
  scene.fog=new T.FogExp2(0xc7e5d7,0.031);
  const sun=new T.DirectionalLight(0xffefcd,1.75);
  sun.position.set(-6,11,4);
  scene.add(new T.HemisphereLight(0xfff9f0,0xa5b5ae,1.9),sun);
  const geo=new T.BoxGeometry(), mat=new T.MeshLambertMaterial();
  const batches=new Batcher(scene,()=>[{geometry:geo,material:mat}]);
  let id=0,staticCount=0,lastLevel=-1;
  const cube=new T.Object3D(), tint=new T.Color();
  function box(x,y,z,w,d,h,col,tilt=0,yaw=0,nod=0) {
    cube.position.set(x,z,-y);
    cube.rotation.set(nod*deg,-yaw*deg,tilt*deg,'YZX');
    cube.scale.set(w,h,d);
    cube.updateMatrix();
    batches.set(id,'block',cube.matrix);
    batches.tint(id++,tint.set(col));
  }
  function landscape({budget,lod}) {
    const fine=lod>=4, medium=lod>=2;
    const wet=budget.wetness;
    box(0,0,-0.18,100,100,0.3,0x629c60);
    box(0,13,-0.01,62,9,0.035,new T.Color(0x81c4c2).lerp(new T.Color(0x399eac),wet));
    const step=fine?0.5:medium?1:2;
    const grass=Array.from({length:16},(_,i)=>turf(0.08+i*0.033));
    for(let y=-8;y<8;y+=step) for(let x=-10;x<10;x+=step) {
      const r=Math.hypot(x+step/2,(y+step/2)*1.25);
      if(r>9) continue;
      const stripe=Math.abs(Math.floor((x+y*0.3)/1.8))%2;
      const speck=fine?Math.round(1.5+Math.sin(x*67+y*23)*1.5):0;
      box(x+step/2,y+step/2,-0.05,step,step,0.1,grass[(r<6?8:0)+stripe*3+speck]);
    }
    for(let i=0;i<42;i++) {
      const a=2*Math.PI*i/42, h=4+2*Math.cos(i*2.23);
      box(32*Math.cos(a),32*Math.sin(a),h/2-1,10,10,h,0x6a9f9c,0,i*31);
      if(medium) box(33*Math.cos(a),33*Math.sin(a),h-0.65,6,6,h*0.55,0x659695,0,i*31);
    }
    function tree(x,y,h,n) {
      box(x,y,h/4,0.28,0.28,h/2,0x755239);
      const layers=fine?6:medium?3:1;
      for(let k=0;k<layers;k++){
        const size=(1-k/layers*0.82)*h*0.49;
        box(x,y,h*(0.48+0.46*k/layers),size,size,h*(layers===1?0.62:0.24),
          [0x245d52,0x286e58,0x3d835a,0x4a9465,0x66a264,0x8bb566][k],0,n*47+k*17);
      }
    }
    for(let n=0;n<39;n++) {
      const a=n*2.4,d=11+n%7;
      tree(d*Math.cos(a),d*Math.sin(a),2.6+(n%6)*0.64,n);
    }
    for(const s of [-1,1]) for(let i=0;i<5;i++) tree(s*(6.9+i*0.89),4+i*0.93,3.7+i%3,i);
    // Lakeside clubhouse. Silhouette and positions stay fixed at all detail settings.
    box(-1,8,1.15,6.6,3,2.3,0xf7e5ba);
    box(-1,8,2.45,7.4,3.6,0.36,0x9a4e3e);
    box(-1,8,2.82,6.5,2.6,0.38,0xbb6351);
    box(-1,8,3.15,5.9,1.7,0.31,0xd27855);
    for(let i=-3;i<=1;i++) {
      box(i,6.46,1.17,0.78,0.12,1.67,0x345665);
      if(medium) {
        box(i,6.38,1.17,0.055,0.05,1.67,0xeceac9);
        box(i,6.38,1.45,0.78,0.05,0.06,0xeceac9);
      }
    }
    for(const i of [-4,-2.6,-1,0.6,2]) box(i,5.4,1.1,0.14,0.17,2.2,0xf5edce);
    box(-1,5.7,2.25,7,1.4,0.18,0xfef6dd);
    if(fine) {
      for(let i=0;i<32;i++) box(-4.5+i*0.22,6.08,2.53,0.12,0.3,0.2,0xbf6950);
      for(let i=0;i<190;i++) {
        const a=2.4*i,r=6.25+(i%13)/6;
        box(Math.cos(a)*r,Math.sin(a)*r*0.85,0.085,0.075,0.07,0.19,i%4?0x428a50:0xfdd16e,12);
      }
    }
    box(-1.1,2,1.03,0.041,0.041,2.06,0xfffdeb);
    box(-0.76,2,1.88,0.65,0.038,0.38,0xf56a43);
    box(-1.1,2,0.009,0.22,0.18,0.018,0x244c36);
    if(fine) {
      const sphere=ball(2);
      for(let x=0;x<4;x++) for(let y=0;y<4;y++) for(let z=0;z<4;z++)
        if(get(sphere,x,y,z)) box(-0.62+x*0.033,0.2+y*0.033,0.017+z*0.033,0.034,0.034,0.034,0xfffefa);
    } else box(-0.57,0.25,0.065,0.13,0.13,0.13,0xfffefa);
  }
  function person(name,body) {
    const {x,y,yaw,pose}=body, a=yaw*deg;
    const [shirt,skin,cap]={
      gert:[0x1365a1,0xcc814e,0xfff2d4],lerato:[0x8041aa,0x904d35,0xf9cf59],
      player:[0xe85e3e,0xe3aa78,0xfef7ec]
    }[name];
    function part(r,f,z,w,d,h,c,t=0,nod=0){
      box(x+r*Math.cos(a)+f*Math.sin(a),y-r*Math.sin(a)+f*Math.cos(a),z,w,d,h,c,t,yaw,nod);
    }
    const greet=['wave','return','welcome'].includes(pose), nod=pose==='nod';
    box(x+0.22,y+0.09,0.012,1.05,0.52,0.019,0x55854d,0,24);
    for(const s of [-1,1]){
      part(0.14*s,0,0.44,0.2,0.27,0.74,0x253e50);
      part(0.14*s,0.06,0.095,0.23,0.4,0.14,0xf5efe2);
      if(s===1 && greet){
        part(0.43,0,1.38,0.18,0.23,0.48,shirt,-52);
        part(0.66,0,1.72,0.15,0.18,0.53,skin,-14);
        part(0.73,0,2,0.19,0.19,0.24,skin);
      } else {
        part(0.36*s,0,1.13,0.18,0.27,0.35,shirt,6*s);
        part(0.39*s,0.04,0.82,0.16,0.23,0.34,skin);
      }
    }
    part(0,0,1.06,0.56,0.35,0.64,shirt);
    part(0,0,0.78,0.56,0.38,0.08,0x253e50);
    part(0,0.16,1.33,0.23,0.09,0.06,0xf7e6d1);
    part(0,nod?0.16:0,1.56,0.42,0.4,0.4,skin,0,nod?-28:0);
    part(0,nod?0.25:0,1.78,0.48,0.48,0.16,cap,0,nod?-28:0);
    part(0,nod?0.49:0.28,nod?1.59:1.72,0.46,0.23,0.055,cap,0,nod?-28:0);
    part(0,-0.19,1.57,0.43,0.07,0.27,0x4d3831);
    for(const s of [-1,1]) part(0.105*s,nod?0.35:0.205,nod?1.48:1.57,0.045,0.024,0.054,0x372d27);
  }
  function draw(bytes,level) {
    const {lens,actors,shut}=JSON.parse(bytes),cam=camera(lens),policy=detail(level);
    if(lastLevel!==level){
      id=0;
      landscape(policy);
      staticCount=id;
      lastLevel=level;
    }
    id=staticCount;
    if(shut) {
      const {x,y,z,w,d,h}=screen;
      box(x,y,z,w,d,h,0x446e52);
      if(policy.lod>=2) for(let i=0;i<8;i++)
        box(x-w/2+(i+0.5)*w/8,y,z,0.16,d+0.012,h-0.03,0x668c5b);
      box(x,y,h-0.05,w+0.015,d+0.035,0.108,0xadc56e);
    }
    for(const [name,body] of actors) person(name,body);
    for(let i=batches.instances-1;i>=id;i--) batches.remove(i);
    renderer.render(scene,cam);
    const points=actors.map(([name,body])=>{
      const p=new T.Vector3(body.x,1.55,-body.y).project(cam);
      if(lens) {
        const ray=project(eye(lens),eye(body),true);
        if(!ray || Math.abs(ray.u-p.x)>1e-7 || Math.abs(ray.v-p.y)>1e-7)
          throw new Error('Display and sight disagree');
      }
      return {name,x:50*(1+p.x),y:50*(1-p.y)};
    });
    return {points,blocks:id,calls:renderer.info.render.calls};
  }
  return {draw};
}
