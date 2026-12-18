// Read-only. The game supplies the current viewer, target coordinates and visibility.
// X east, Y north, Z up, in metres. Yaw clockwise from north. Positive pitch looks up.
const valid = (...values) => values.every(Number.isFinite);

export function project(camera, target, visible) {
  if (visible !== true || !target || !camera) return null;
  const {x,y,z,yaw,pitch=0,fovX=90,fovY=60,limit=100} = camera;
  if (!valid(x,y,z,yaw,pitch,fovX,fovY,limit,target.x,target.y,target.z) ||
      Math.abs(pitch)>=90 || fovX<=0 || fovX>=180 || fovY<=0 || fovY>=180 || limit<=0) return null;
  const dx=target.x-x, dy=target.y-y, dz=target.z-z;
  const distance=Math.hypot(dx,dy,dz);
  if (!Number.isFinite(distance) || distance>limit) return null;
  const a=(yaw%360)*Math.PI/180, p=pitch*Math.PI/180;
  const right=dx*Math.cos(a)-dy*Math.sin(a);
  const planar=dx*Math.sin(a)+dy*Math.cos(a);
  const forward=planar*Math.cos(p)+dz*Math.sin(p);
  const up=dz*Math.cos(p)-planar*Math.sin(p);
  if (!(forward>1e-6)) return null;
  const u=right/(forward*Math.tan(fovX*Math.PI/360));
  const v=up/(forward*Math.tan(fovY*Math.PI/360));
  if (!valid(right,up,forward,u,v) || Math.abs(u)>1+1e-10 || Math.abs(v)>1+1e-10) return null;
  return {right,up,forward,distance,u,v};
}

// Receive only the ball the host authorised for this viewer and tick.
// The host defines the map's Y direction and passes TILE_M. Height is absolute metres.
export function golfBallView(input) {
  if (!input || input.visible!==true || input.tick!==input.ballTick ||
      !Number.isSafeInteger(input.tick) || input.tick<0) return null;
  const {player,ball,tileM,northSign,eyeM,ballM,yaw,pitch}=input;
  if (![1,-1].includes(northSign) || !valid(tileM,eyeM,ballM,player?.x,player?.y,ball?.x,ball?.y) ||
      tileM<=0) return null;
  const point=(t,z)=>({x:t.x*tileM,y:northSign*t.y*tileM,z});
  const view=project({...point(player,eyeM),yaw,pitch},point(ball,ballM),true);
  if (!view) return null;
  const x=Math.round(view.right*100), z=Math.round(view.forward*100);
  if (z<=0) return null;
  const side=x===0?'centre':x<0?'left':'right';
  return {rightCm:x,forwardCm:z,upCm:Math.round(view.up*100),side};
}

export function sideQuestion(view) {
  if (!view || !Number.isSafeInteger(view.rightCm) || !Number.isSafeInteger(view.forwardCm) ||
      view.rightCm===0 || view.forwardCm<=0) return null;
  return 'Local ball X='+view.rightCm+' cm, forward='+view.forwardCm+
    ' cm. Negative X means left, positive means right. Which side?';
}
