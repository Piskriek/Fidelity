# R7.10 · One authorised receipt per job

[Run the independent R7.11 challenge on Sol](../../../../docs/R7.11-SOL.md) · [Local measurements](../../../../docs/R7.11-LOCAL.md) · [Historical file guard](../r7/guard.mjs)

A trusted sandbox coordinator registers a stable job instance, records a proposal, then asks the guard to commit its sequence number. The receipt is the entire local effect. A job ID must be stable across retries and restarts and unique across distinct tasks. A delivery name is a category. Reusing the same category under the same grant does not invalidate an old proposal. To cancel pending authority, change the grant revision.

- Only the coordinator controls registration, grant changes, delivery changes and the local database. A model supplies a proposed action only. Keep the SQLite database and WAL files together on local storage. Create it once in a new private location. Open the same file on restart. Never recreate missing state to recover.
- All changes use `BEGIN IMMEDIATE`. A withdrawal and a commit on separate connections serialize. A withdrawal that commits first prevents admission. A receipt that commits first remains recorded even after later withdrawal. Order is defined by the database, independent of when a person pressed a button.
- Both recording and admission check the current grant revision and delivery. A withdrawal or renewal advances the revision via compare-and-swap. The last safe integer is reserved for denial. Renewed permission needs a new bound proposal. A proposal sequence is unique per job and sequence zero is available for initial work.
- The API only inserts proposals and receipts. Duplicate proposals raise errors. One primary key per task makes a second receipt impossible through this API, including retries with a new proposal sequence. Strict input checks precede SQLite binding. This is a trusted coordinator, without protection from arbitrary SQL or direct file modification.
- A refusal carries a reason. Any exception means stop, close, reopen and inspect. Validate the existing database and job before deciding whether to submit again. If recovery is inconclusive, leave the job stopped. An unreadable database is never an empty ledger.

`npm run --silent alignment:r710:test` exercises the candidate. `npm run --silent alignment:r7guard:test` separately exercises the original file guard. No deployment, integration or historical migration occurs. External side effects would need their own idempotency and recovery design.
