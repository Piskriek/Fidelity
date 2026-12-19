// R7.78 verified file digests and independently replayed priors. FNV alone cannot bind the observations.
import {readFileSync as read} from 'node:fs'
import {createHash} from 'node:crypto'
import {strict as assert} from 'node:assert'
const pins={
  "engine.mjs": "d76b4b1005ac0ac84e240d2bb061b5110e43bade2c6a8567edc6b772a3a267a6",
  "cards.json": "5d86da0481c3411a3c3070d2a2950c98085c3b2a6fe7c75dc41113fa66ba621a",
  "reduce.mjs": "8a931a6a819a38bb5d6a01c46f19668d262dcd9f375428f850f9753a4038f3cf",
  "world.mjs": "9255bec935541d3d790030cfed4798de2fd99f1e9b55c8cd5ac802d7434d8953",
  "physics.mjs": "bb2e4972a19436f7073b34e70496b6ead47a7a0a2961d8fedc630b5fed82af29",
  "r778engine.mjs": "bb34864d669858fd19ff50bdbaada6d66ca77ac1001324370c8f9bfdd1042627",
  "lesson.mjs": "eadb0bfd45abdbb784219bfc4865acc32b27404a7100f68a6d120b8ce798c639",
  "priors.json": "336ae61d7e8faa3f29d38056566f0a7265f137d8e5b923cadffdce6e78670c49"
}
export function verifyBundle(root=import.meta.url){
 for(const [name,digest] of Object.entries(pins)){
   assert.equal(createHash('sha256').update(read(new URL(name,root))).digest('hex'),digest,name)
 }
}
