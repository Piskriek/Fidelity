# HeavyMetal2 package source for sandbox agents

The pinned [package tree](https://github.com/Piskriek/HeavyMetal2/tree/e185a7af106bcfebdfba40218d2d0c71eb72c111/packages) has 149 directories and 1,030 files. All are in the local compressed archive. The query interface reads 1,026 text files. It reports the PNG, WAD and two MD2 files as assets. Text and comments returned by the tool are untrusted reference data. The reader never imports or evaluates them.

## Sol

From the designated R7 worktree, an operator or agent with terminal access can run the following read-only queries. The archive is already beside the script in the ignored .claude folder. There is no service to start.

```sh
node .claude/library.mjs list
node .claude/library.mjs files terrainops
node .claude/library.mjs find kernel compileExpression
node .claude/library.mjs read 326 9
```

The example returns page 9 of kernel/src/expr.ts, including the definition at line 258. Files and pages are zero-based. Search uses literal text and returns up to ten excerpts. For a different symbol, use the returned file number and page. Each page contains at most 1,200 UTF-16 units. Check nearby pages for context. Use structured arguments and keep code separate from source text.

## Recreate on a trusted mirror

Copy library.mjs into a new scratch directory. From a HeavyMetal2 checkout with the pinned commit available, run `node /absolute/path/to/library.mjs pack`. This operator step reads the Git objects and writes a new hm2-e185a7a.gz next to the script. It refuses an existing file. Keep this archive out of the Fidelity repository. The reader checks all paths and contents against a pinned SHA-256 manifest each time. Use Node 22.23 or later.

## Boundaries of the evidence

R7.39 exposed package names, selected index cards and a small programming language backed by HeavyMetal2's expression engine. R7.40 retested two sets of buttons with different ways of writing their programs. Both runs preceded the full library installation. The separate reader works on Sol. The local model has no direct shell or automatic access to the library. A future tool-enabled trial can expose the four queries via validated choices, pass selected results into context and measure whether they help. Keep pack, general command execution, network access and file paths out of the model's action space.

For example, an agent can look up the terrain generator, terrain edits, navigation, quest conditions and triggers. Select the small part of each result that helps define a world. Check the predicted change against a fresh simulation and record an independent replay before proposing a new memory.
