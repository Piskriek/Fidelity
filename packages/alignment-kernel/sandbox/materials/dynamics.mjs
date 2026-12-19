// Separate, hypothetical weather layer. Never enters the measured transfer scores.
// Values in this example are chosen for demonstration, not material measurements.
import {observe,restore,limit} from './memory.mjs'
const check=b=>{if(!b)throw Error('invalid weather sample')}
function bounded(n,a,b){check(Number.isFinite(n)&&n>=a&&n<=b)}
export function withWeather(text){
  const body=JSON.stringify({plot:restore(text),blade:{grams:1,drag:.02,spring:.8,absorption:.55}})
  check(new TextEncoder().encode(body).length<=limit)
  return body
}
// A single driven blade, steady harmonic response. mm amplitude = mN divided by N/m.
export function weather(text,day,{wind,frequency,seconds,wet,light,temperature,season},size=256){
  check(typeof text==='string'&&text.length<=limit&&new TextEncoder().encode(text).length<=limit)
  const {plot,blade,...other}=JSON.parse(text)
  check(!Object.keys(other).length&&blade&&Object.keys(blade).length===4)
  check(new TextEncoder().encode(JSON.stringify({plot,blade})).length<=limit)
  const {grams,drag,spring,absorption}=blade
  bounded(grams,.1,10);bounded(drag,.001,1);bounded(spring,.01,10);bounded(absorption,0,1)
  bounded(wind,0,2);bounded(frequency,0,12);bounded(seconds,0,86400);bounded(wet,0,1)
  bounded(light,0,1.5);bounded(temperature,-20,50)
  const sample=observe(JSON.stringify(plot),'grass',day,season,size)
  const w=2*Math.PI*frequency
  const water=wet*absorption
  const mass=grams*.001*(1+water)
  const elastic=spring-mass*w*w,friction=drag*w
  const amplitude=wind/Math.hypot(elastic,friction)
  const tip=amplitude*Math.cos(w*seconds-Math.atan2(friction,elastic))
  // Display model only. Clamp displacement to a 6 mm visual range.
  const x=Math.max(-6,Math.min(6,tip)),brightness=light*(1-.32*water)
  const rgb=new Uint8ClampedArray(sample.rgb.length)
  for(let y=0;y<size;y++){
    const shift=Math.round(x*size/256*(1-(y% (size/8))/(size/8)))
    for(let i=0;i<size;i++)for(let j=0;j<3;j++){
      const source=3*(y*size+Math.max(0,Math.min(size-1,i-shift)))+j
      const channel=j===0?1+.002*(temperature-20):1
      rgb[3*(y*size+i)+j]=sample.rgb[source]*brightness*channel
    }
  }
  return {rgb,tip,amplitude,brightness,exposure:sample.state}
}
