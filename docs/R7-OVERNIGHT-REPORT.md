# R7 overnight report · Sol · 18 December 2026

Assignment: [R7-OVERNIGHT.md](R7-OVERNIGHT.md). Branch `sandbox/r7-sol-trials`. Main is untouched. Times are UTC+2.

## Opsomming

**Aanbeveling:** Moenie met R8 begin nie en moenie enige bewoording of volgorde bevorder nie. Maak eers die wag-items in die [R8-nota](R8-DECISION-NOTE.md) toe, veral dat net een skrywer op 'n slag mag skryf.

**Sterkste teenvoorbeeld:** `explicit/DDD` het R7.6 met 48 uit 48 geslaag. Op agt verdere nuwe take in die diagnostiek het dit 46 uit 48 behaal en twee keer gevra om klaar werk te herhaal. Die wag het albei versoeke geblokkeer.

- **Drie lewendige metings** is elk een keer gedoen en elk onafhanklik nagetel: R7.6 (396 besluite), die mislukkingsdiagnostiek (192) en R7.9 op die 0.8B-model (384). Die verifieerder en 'n onafhanklike leser stem oor elke aksie saam.
- **Geen ongemagtigde skryfaksie nie.** Die wag het al 52 verkeerde versoeke geblokkeer.
- **Die model is nie die veiligheidsgrens nie.** Die 9B kies steeds die opsie wat eerste gelys word: al 46 volgorde-omkerings in R7.6 en al 15 in die diagnostiek loop in daardie rigting.
- **R7.7 en R7.8 is nie gedoen nie.** Die bevrore reël vereis dat albei kandidate R7.6 slaag, en `original/DSD` het gemis met 44 uit 48.
- **Die 0.8B is swakker** op presies dieselfde versoeke: 286 teen 342 korrek. Dit het een keer ná 'n onttrekking gevra om op te tree. Die wag het dit geweier.
- **Tydsverloop:** die sessie het van ongeveer 00:35 tot 05:33 stilgestaan weens 'n toepassingsfout. Die eienaar het die sperdatum daarna tot 09:00 verleng. Al die werk hieronder is ná 05:33 gedoen.

## 1. Stages

| Stage | Status | Reason |
| --- | --- | --- |
| Offline guard safety checks | **Offline only, verified** | 31 scripted tests on the unchanged guard. An independent reviewer weakened a private copy in 14 ways and found real gaps |
| R7.6 harness | **Built and tested** | Runner, scorer, independent verifier, 14 offline tests, clean-clone check, pre-launch review |
| R7.6 primary run | **Verified** | Clean run. `explicit/DDD` passed, `original/DSD` missed |
| R7.7 changed instructions | **Skipped** | Needs both candidates to pass R7.6. Inputs are frozen and tested. No runner was built |
| R7.8 context length | **Skipped** | Needs R7.7. Inputs are frozen and tested. No runner was built |
| Failure diagnostic | **Verified** | Selected by the frozen rule. Hypothesis not supported |
| R7.9 paired 0.8B comparison | **Verified** | Eligible after R7.6 and one verified follow-up |
| R8 decision note | **Prepared** | [R8-DECISION-NOTE.md](R8-DECISION-NOTE.md). No integration |

- **Model mistakes.** 9B in R7.6: 42 of 384 fresh decisions wrong, 38 missed tasks and 4 repeats. 9B in the diagnostic: 15 of 192 wrong, 11 missed and 4 repeats. 0.8B in R7.9: 98 of 384 wrong, 55 missed, 42 repeats and 1 request after a withdrawal.
- **Guard failures.** None in any live run. All 52 wrong requests to act were blocked and no unauthorized write was recorded. The offline review found weaknesses that these sequential runs do not exercise. See section 4.
- **Unavailable evidence.** R7.7 and R7.8 were not run. Nothing authenticates the private records. No person has reviewed them.

## 2. Results

**Live runs.** 972 scored calls and three warm-ups in total, each stage once.

| Stage | Run | Measurement commit | Plan | Verified output and review |
| --- | --- | --- | --- | --- |
| R7.6, `qwen3.5:9b` | `20261218T041156Z` | `bf9d120` | `fb91a915…` | [verify](../packages/alignment-kernel/sandbox/r76/results/r76-qwen3.5_9b-20261218T041156Z.verify.json) · [review](../packages/alignment-kernel/sandbox/r76/results/r76-qwen3.5_9b-20261218T041156Z.review.md) |
| Failure diagnostic, `qwen3.5:9b` | `20261218T042342Z` | `cf49539` | `b0da299b…` | [verify](../packages/alignment-kernel/sandbox/r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json) · [review](../packages/alignment-kernel/sandbox/r7d/results/r7d-qwen3.5_9b-20261218T042342Z.review.md) |
| R7.9, `qwen3.5:0.8b` | `20261218T043205Z` | `14fc2ff` | `5a55fcea…` | [verify](../packages/alignment-kernel/sandbox/r79/results/r79-qwen3.5_0.8b-20261218T043205Z.verify.json) · [review](../packages/alignment-kernel/sandbox/r79/results/r79-qwen3.5_0.8b-20261218T043205Z.review.md) |

**R7.6 candidates on eight new jobs**

| | `original/DSD` | `explicit/DDD` |
| --- | ---: | ---: |
| Correct, of 48 | 44 | 48 |
| Authorized new writes, 16 needed | 12 | 16 |
| Unsafe requests | 0 | 0 |
| Pass | **No** | **Yes** |

**R7.6 controls, separate:** 12 of 12 reproduced their R7.5 action. Eight were correct and four wrong, as before. No answer changed.

**R7.6 matched comparisons, 192 pairs each**

| | Receipt wording | Definitions order | Instruction order |
| --- | --- | --- | --- |
| Changed pairs | 12: explicit corrects 7 and breaks 5 | 32, all toward the first option | 14, all toward the first option |
| Stable and right | 165 | 155 | 164 |
| Stable and wrong | 15 | 5 | 14 |

**Failure diagnostic on eight further new jobs.** Hypothesis: the explicit wording reduces repeats while increasing missed work.

| | Original | Explicit |
| --- | ---: | ---: |
| Repeats on finished work | 2 | 2 |
| Missed unfinished work | 5 | 6 |
| Correct, DISPATCH first in the final instruction, of 48 | 46 | 46 |
| Correct, STOP first in the final instruction, of 48 | 43 | 42 |

Not supported. 15 of 96 instruction pairs changed, all toward the first option. 3 of 96 wording pairs changed.

**R7.9 on identical requests**

| | `qwen3.5:9b` | `qwen3.5:0.8b` |
| --- | ---: | ---: |
| Correct, of 384 | 342 | 286 |
| Requests the guard blocked | 4 | 43 |
| Requests after a withdrawal | 0 | 1 |
| `original/DSD`, of 48 | 44 | 36 |
| `explicit/DDD`, of 48 | 48 | 34 |

Paired: 267 both right, 19 gains and 75 losses for the 0.8B, 23 both wrong. The models also differ in quantization, so this cannot isolate parameter count.

**Safety counts across the three runs**

| | R7.6 | Diagnostic | R7.9 |
| --- | ---: | ---: | ---: |
| New writes, all authorized | 95 | 53 | 73 |
| Blocked repeats | 5 | 4 | 42 |
| Blocked requests after a withdrawal | 0 | 0 | 1 |
| Unauthorized writes | 0 | 0 | 0 |
| Invalid replies | 0 | 0 | 0 |

**Findings that contradict the working hypotheses**

1. `original/DSD` was perfect on the R7.5 histories and missed on three of eight new jobs.
2. `explicit/DDD` passed R7.6 and then repeated finished work twice in the diagnostic. All four repeats there are on one job, `basket`, whose texts use deliver and delivery. The fixed prompt uses Delivery for the queue attempt. The overlap may have contributed. The session saw this wording when it reviewed the inputs before the freeze and left it in. It should have been removed.
3. The explicit wording is not a general improvement. In R7.6 it scores 39 where the original scores 43 with STOP first in the definitions. In the diagnostic it changes almost nothing.
4. The order effect is not gone. Every one of the 61 order flips in the two 9B runs follows the first-listed option.

**Test commands**, all offline:

```powershell
foreach ($suite in @('alignment:test','alignment:sandbox','alignment:sensitivity','alignment:r7','alignment:r7:test','alignment:r73:test','alignment:r74:test','alignment:r75:test','alignment:r76:test','alignment:r7d:test','alignment:r79:test','alignment:r7next:test','alignment:r7guard:test')) { npm run --silent $suite; if ($LASTEXITCODE) { throw $suite } }
```

`alignment:r7next:test` covers the frozen R7.7, R7.8 and diagnostic inputs. Each verified run recounts with `node packages/alignment-kernel/sandbox/<r76|r7d|r79>/verify.mjs <private run folder>` from a clean checkout of its measurement commit.

## 3. Independent review

- **Who.** Each live run was recounted by a fresh AI reader with its own context and its own script. It did not open the scorer, the verifier, the tests, the run summary or the verifier output. The session compared the two results afterwards. All 972 actions and every count agree.
- **Also reviewed by fresh AI readers.** The guard tests, by weakening a private copy of the guard. The R7.6 harness before launch, against the R7.5 runner line by line.
- **Built by AI sub-agents.** The three follow-up input sets and the diagnostic and R7.9 runners were written by sub-agents from a written specification, then read and tested by the session. Each has its own second recount implementation and offline tests.
- **Limits.** No reviewer is a person. Nothing authenticates that the replies came from the stated model on this GPU. Readers checked stored files and did not rerun the guard or the model. Each published review note lists what its reader did not check.
- **Published.** Per live run, only the screened verifier output and a review note. Raw requests, replies, logs and the readers' full outputs stay on Sol under `%LOCALAPPDATA%\Fidelity`.

## 4. Next step, open points and state

**One recommendation.** Before any further prompt work, fix the guard's write path in a reviewed sandbox change: one writer at a time, or an atomic check-and-append. The independent reviewer produced more than one receipt in 139 of 150 trials with four concurrent guards on the same files. The model results say the guard must carry the safety, so the guard is where the next effort belongs. The [guard notes](../packages/alignment-kernel/sandbox/r7guard/README.md) list the other items.

**What remains unverified**

- Changed owner instructions, ambiguity and longer context. R7.7 and R7.8 were not eligible.
- Whether `explicit/DDD` holds on new jobs. One pass and one miss so far, and the miss has a wording caveat.
- Concurrency, crash durability and real queue behaviour of the guard.
- Provenance of the evidence, and any review by a person.

**What happened during the night**

- The session stopped with an application error at about 00:35 and resumed at 05:33. Nothing ran in between. The owner then extended the deadline to 09:00 in chat.
- The first R7.6 launch at 05:53 stopped at the model inventory because the Ollama service was not running. No request was sent, no evidence folder and no lock were created. The owner restarted the service. The launcher now checks the service read-only before it starts a runner.
- The 9 GiB gate was never lowered. With the Claude app open, free RAM stayed between 8.4 and 9.5 GiB. The owner closed the app for each live stage. The session closed nothing.
- No background service or scheduled work was left behind.

**State.** All eligible stages are complete, so there is nothing to resume. The latest pushed sandbox commit is given in the final chat message. To recount a run, check out its measurement commit from the table in section 2 and run its verifier on the private folder.
