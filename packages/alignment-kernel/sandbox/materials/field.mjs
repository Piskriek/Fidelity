// Six synthetic fields in display space. The inputs are statistics, never photo pixels.
export const subjects = Object.freeze(['grass','bark','leaves','soil','water','light'])
export const codes = Object.freeze(Array.from({length:64},(_,i)=>[i>>4,(i>>2)&3,i&3].map(x=>x+1).join('')))
export const N=256
const clamp=x=>Math.min(1,Math.max(0,x))
function hash(x,y,s){
  let h=Math.imul(x,374761393)^Math.imul(y,668265263)^s
  h=Math.imul(h^(h>>>13),1274126177)
  return ((h^(h>>>16))>>>0)/2147483648-1
}
function noise(x,y,s){
  const i=Math.floor(x),j=Math.floor(y),a=x-i,b=y-j
  const u=a*a*(3-2*a),v=b*b*(3-2*b)
  return (1-v)*((1-u)*hash(i,j,s)+u*hash(i+1,j,s))+v*((1-u)*hash(i,j+1,s)+u*hash(i+1,j+1,s))
}
function feature(k,x,y,s){
  const n=(a,b,i=0)=>noise(a,b,s+101*i)
  const hill=n(x/48,y/48,1),grain=n(x*.6,y*.6,2)
  if(k==='bark'){
    const z=x+4*hill+1.7*n(x/11,y/17,3)
    const g=n(z/6,y/28,4)
    return .4*hill+.33*grain+.5*n(z/2,y/10,5)+g-.95*Math.exp(-Math.abs(g)*13)
  }
  if(k==='water'){
    const z=y+3*n(x/26,y/9,3)+hill*7
    const g=n(x/11,z/2,4)
    return -.008*y+.18*grain+.8*g+.7*n(x/17,z/5,5)+1.5*Math.max(0,g-.45)
  }
  if(k==='light'){
    const clouds=hill+.52*n(x/18,y/11,3)+.24*n(x/6,y/5,4)+.1*grain
    return y/110+1.3*clamp(clouds-.22)+1.2*Math.exp(-((x-145)**2+(y-214)**2)/3700)
  }
  if(k==='soil'){
    const v=n(x/18,y/19,3)+.28*n(x/4,y/5,4)
    return .45*hill+.69*grain+.5*n(x/6,y/5,5)-1.5*Math.exp(-Math.abs(v)*9)
  }
  // Scatter tapered blades or fallen leaves. Neighbouring cells can overlap.
  const grass=k==='grass',d=grass?5:19
  const i=Math.floor(x/d),j=Math.floor(y/d)
  let level=-2,f=-.67+.47*hill+.37*grain
  for(let a=i-2;a<=i+2;a++)for(let b=j-2;b<=j+2;b++){
    const z=hash(a,b,s+42)
    if(z<=level)continue
    const X=x-(a+.5+.43*hash(a,b,s+1))*d,Y=y-(b+.5+.43*hash(a,b,s+2))*d
    const t=hash(a,b,s+3)*2.9,c=Math.cos(t),sn=Math.sin(t)
    const u=(c*X+sn*Y)/(d*(1.6+.47*hash(a,b,s+4)))
    if(Math.abs(u)>1)continue
    const v=(c*Y-sn*X+d*.18*u*u)/(d*(grass?.19:.71))
    if(Math.abs(v)>(grass?1-u:1-u*u))continue
    level=z
    f=hash(a,b,s+5)+.33*hill+.12*grain+.24+.36*v
    if(!grass)f+=.5*Math.exp(-Math.abs(v)*17)+.12*Math.sin(29*(u-Math.abs(v)*.4))
  }
  return f
}

// Each xy pair shares a base field across four grain mixtures.
export function surface(k,seed,xy,size=N){
  if(!subjects.includes(k)||!Number.isInteger(seed)||!/^([1-4]){2}$/.test(xy)||![128,256,512].includes(size))throw Error('surface')
  const a=2**(2-Number(xy[0])),b=2**(2-Number(xy[1]))
  const field=new Float32Array(size*size),fine=new Float32Array(size*size)
  for(let i=0;i<field.length;i++){
    const x=((i%size)+.5)*N/size,y=(Math.floor(i/size)+.5)*N/size
    field[i]=feature(k,128+(x-128)*a,128+(y-128)*b,seed)
    fine[i]=noise(x*.94,y*.94,seed+1111)
  }
  return {field,fine}
}
export function colour({field,fine},digit,palette,state=0){
  const amplitude=[0,.04,.26,.65,1.25][digit]
  let sum=0,sq=0
  const raw=field.map((x,i)=>x+fine[i]*amplitude)
  for(const v of raw){sum+=v;sq+=v*v}
  const mu=sum/raw.length,scale=Math.sqrt(Math.max(1e-12,sq/raw.length-mu*mu))
  const data=new Uint8ClampedArray(raw.length*3)
  for(let i=0;i<raw.length;i++)for(let c=0;c<3;c++){
    const z=(raw[i]-mu)/scale
    data[i*3+c]=(palette[c]+palette[c+3]*z)*(1-state*.25)
  }
  return data
}
export function render(k,seed,code,palette,size=N,state=0){
  if(!codes.includes(code))throw Error('code')
  return colour(surface(k,seed,code.slice(0,2),size),Number(code[2]),palette,state)
}
export function measure(rgb){
  if(rgb.length!==3*N*N)throw Error('256 RGB')
  const l=new Float64Array(N*N),sum=[0,0,0],sq=[0,0,0]
  for(let i=0;i<l.length;i++){
    for(let c=0;c<3;c++){
      const v=rgb[3*i+c]
      sum[c]+=v;sq[c]+=v*v
    }
    l[i]=.2126*rgb[i*3]+.7152*rgb[i*3+1]+.0722*rgb[i*3+2]
  }
  const mean=sum.map(v=>v/l.length)
  const palette=[...mean,...sq.map((v,i)=>Math.sqrt(Math.max(0,v/l.length-mean[i]**2)))]
  const diff=(dx,dy)=>{
    let v=0
    for(let y=0;y<N-dy;y++)for(let x=0;x<N-dx;x++){
      const p=y*N+x
      v+=Math.abs(l[p]-l[p+dy*N+dx])
    }
    return v/((N-dx)*(N-dy))
  }
  const d=[1,8,32].flatMap(h=>[diff(h,0),diff(0,h)])
  return {palette,d,extra:[diff(3,0),diff(0,3),diff(3,3)]}
}
export function rmse(a,b){
  if(!Array.isArray(a)||!Array.isArray(b)||!a.length||a.length!==b.length||![...a,...b].every(Number.isFinite))throw Error('invalid score')
  return Math.sqrt(a.reduce((v,x,i)=>v+(x-b[i])**2,0)/a.length)
}
export function candidates(k,seed,palette){
  const table={}
  for(const code of codes.filter(c=>c.endsWith('1'))){
    const xy=code.slice(0,2),f=surface(k,seed,xy)
    for(let m=1;m<=4;m++)table[xy+m]=measure(colour(f,m,palette)).d
  }
  return table
}
