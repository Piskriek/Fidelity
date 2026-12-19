// Independent fixed donor labels. Does not use the history builder or subject offsets.
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {render,measure} from '../field.mjs'
const record=JSON.parse(readFileSync(new URL('../observations.json',import.meta.url)))
const donors={grass:'soil',bark:'water',leaves:'light',soil:'grass',water:'bark',light:'leaves'}
export function checkDonors(sites){
  assert.equal(Object.keys(sites).length,24)
  for(const [key,donor] of Object.entries(donors)){
    for(const view of ['base','turn','dim','zoom']){
      const site=sites[key+'-'+view]
      for(const [arm,k] of [['lesson',key],['decoy',donor]]){
        const p=record.practice[k],code=record.picks[k].feedback
        const actual=measure(render(k,p.seed,code,p.palette)).d
        assert.deepEqual(site[arm],{code,target:p.target,actual})
      }
      assert.notDeepEqual(site.lesson,site.decoy)
    }
  }
}
