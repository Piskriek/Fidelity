# R7.80 contract: The first story

**Scope.** This folder holds one pure, deterministic `world.mjs` (no imports, Node 22 or later) with fictional story data and local scoring. There are no prompts, no engine, no model and no I/O. Codex's coordinator calls the exports, asks Qwen for names and prose, and runs the one measurement.

**Setting.** A valley on the golf course, where residents prepare a night walk with lanterns and a footbridge. The design names no characters. The seven colours are starting lenses, not identities, and nothing maps colours to metals or a destiny. Lore is a story residents may tell one another, never a law.

## Exports

- `ROLES`: 7 frozen `{ colour, lens, question }` in this order: Red (Root), Orange (Sacral), Yellow (Solar), Green (Heart), Blue (Throat), Indigo (Third Eye), Violet (Witness). `lens` plus `question` is under 150 characters.
- `VARIANTS`: `['first', 'echo', 'turn', 'unclear', 'council']`.
- `SCENES`: 7 frozen `{ title, place, actions, variants }`, one per role in the same order.
  - `actions`: three distinct `lower_snake_case` tokens. The same menu applies to every variant of a place.
  - `variants`: a plain object with exactly the five keys. Each value is `{ facts, best, outcomes }`.
    - `facts`: at most 245 characters, observable, with no commands.
    - `best`: one of the three actions, uniquely defensible from the facts.
    - `outcomes`: one entry per action, each a concrete observed consequence of at most 110 characters, with no scoring labels.
- **The variants:**
  - `first`: a resident acts and sees the consequence; another resident later receives that story.
  - `echo`: a different situation in which the same best still works.
  - `turn`: one key difference flips the best.
  - `unclear`: the facts cannot settle it, and the best is the place's investigate, hold or listen token.
  - `council`: a fresh related dilemma for all seven.
- `resolve(i, variant, token)` returns `{ outcome, fit }` (fit = `token === best`). It returns `null` for anything invalid: a non-integer or out-of-range `i`, an unknown or inherited variant key, or a token that is not a string or not on that place's menu. There is no fallback, no state, no votes and no history: the facts never depend on earlier choices.

## Balance (tested)

- Across the 35 variants, each action slot (0, 1, 2) is best between 10 and 13 times.
- Within a place, no token is best in more than 3 of the 5 variants, and every token is best at least once.
- `turn` always differs from `first`, `echo` always equals `first`, and `unclear` is always the investigate token.

**Files.** `world.mjs`, `world.test.mjs`, `README.md` (guide: the antidote mapping, design choices, limits, challenge and response) and `FROZEN.sha256`.
