import {windows,build} from './protocol.mjs'
import {save} from '../practice.mjs'
const [, ,practiceDir,outputDir]=process.argv
const inputs=await windows(practiceDir,0)
save(outputDir,'practice.json',inputs)
save(outputDir,'sites.json',build(inputs))
