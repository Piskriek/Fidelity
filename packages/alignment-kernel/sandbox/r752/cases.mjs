// Reuse the eight R7.48 synthetic game measurements. These are constructed poses.
import {readFileSync} from 'node:fs';
import {golfBallView,sideQuestion} from './perspective.mjs';
const shots=JSON.parse(readFileSync(new URL('../r748/shots.json',import.meta.url))).offsets;

export function cases(){
  return Array.from({length:16},(_,i)=>{
    const j=Math.floor(i/2),[lat,past]=shots[j];
    const u=1300+j*71,v=2600-83*j;
    const [bx,by]=j%2?[u+past,v-lat]:[u+lat,v+past];
    const yaw=[0,270,180,90,0,90,0,90][j]+180*(i%2);
    const [x,y]=[[u,v-400],[u-400,v],[u,v+400],[u+400,v]][(yaw/90)%4];
    const tile=(a,b)=>({x:a/200,y:b/200});
    const input={tick:i,ballTick:i,visible:true,player:tile(x,y),ball:tile(bx,by),yaw,
      northSign:1,tileM:2,eyeM:1.5,ballM:0};
    const view=golfBallView(input);
    return {input,view,prompt:sideQuestion(view)};
  });
}
if(process.argv[2]==='--queries') console.log(JSON.stringify(cases().map(c=>c.prompt)));
