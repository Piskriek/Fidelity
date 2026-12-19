import {measure,N} from '../field.mjs'

// Preserve the R7.66 measurement and secondary probes without changing the frozen verifier input.
export function measureV2(rgb){
  if(!(rgb instanceof Uint8Array||rgb instanceof Uint8ClampedArray))throw Error('RGB bytes')
  const legacy=measure(rgb)
  const l=new Float64Array(N*N)
  for(let i=0;i<l.length;i++)l[i]=.2126*rgb[i*3]+.7152*rgb[i*3+1]+.0722*rgb[i*3+2]
  const diff=(dx,dy)=>{
    let v=0
    for(let y=0;y<N-dy;y++)for(let x=Math.max(0,-dx);x<N-Math.max(0,dx);x++){
      const p=y*N+x
      v+=Math.abs(l[p]-l[p+dy*N+dx])
    }
    return v/((N-Math.abs(dx))*(N-dy))
  }
  const detail=[2,4,16].flatMap(h=>[diff(h,0),diff(0,h),diff(h,h),diff(-h,h)])
  return {...legacy,v2:[...legacy.d,...detail]}
}
