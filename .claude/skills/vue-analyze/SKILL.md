---
name: vue-analyze
description: Analyze Vue 3 component structure and suggest performance and code-reuse optimizations, as a prioritized report with file:line references. Use this whenever the user asks to review, audit, profile, or optimize Vue components, views or composables, asks why a page is slow or re-rendering, wants duplicated logic found or extracted into a composable or shared component, asks whether a .vue file is too big, or says things like "clean up the frontend", "what should I refactor in client/src", or "find reuse opportunities". Report only; it never edits files.
argument-hint: "[path to a .vue file or folder, default client/src]"
---

# Vue component analysis

Produce a prioritized, evidence-backed report on the structure, performance and reuse of Vue components. This skill only reports. Editing `.vue` files in this repo is delegated to the `vue-expert` subagent (see CLAUDE.md), so end by offering that as a next step instead of changing anything.

## Why a scan first, then reading

Pattern matching finds candidates quickly but cannot tell a real problem from a harmless one: a `formatDate()` call in a template is fine, while a `.filter().sort()` in a method called from a `v-for` is not. So run the scan to decide where to look, then read the flagged code before reporting anything. A finding you did not read is a guess, and the user will lose trust in the report after one wrong claim.

## Steps

1. **Resolve the target.** Use the argument if given (a file or folder), otherwise `client/src`. Confirm it exists.
2. **Run the scan** from the repo root:
   ```
   python .claude/skills/vue-analyze/scripts/scan_components.py <target>
   ```
   It prints JSON: per-file line counts (template/script/style), API style, risky-pattern flags, and cross-file duplicate functions (`identical_bodies` and `same_name_different_body`). Thresholds follow client/CLAUDE.md: template over 100 lines, script over 150.
3. **Read the flagged code.** Open each file with flags, the largest files, and every file named in a duplicate group. For a whole-`client/src` run, read the top 5 to 8 by flag count and size rather than every file; say in the report which files you did not read.
4. **Check the categories below**, using the reference lists. Also read `client/src/composables/`, `client/src/api.js` and the router in `client/src/main.js`, so you know what already exists before suggesting a new composable and can check routing and API-layer issues (the scan only looks at `.vue` files).
5. **Write the report** in the format below.

## What to look for

**Performance** (only report what you confirmed by reading):
- A method or inline template expression doing filter/sort/reduce work that should be a `computed`, especially when called from `v-for` or several times per render.
- `.sort()` on a reactive array inside a `computed`: it sorts in place and mutates the source. Suggest `[...arr].sort()`.
- `v-for` with no `:key` or an index key. Keys should be stable ids (`sku`, `id`, `month`).
- `v-if` on something toggled frequently (suggest `v-show`), or `v-show` hiding heavy content that is rarely shown (suggest `v-if`).
- A `watch` that fires an API call on every keystroke or slider move with no debounce or stale-response guard.
- Several watchers on the same inputs that each reload, causing duplicate requests.
- Modals or heavy components imported eagerly but shown rarely: `defineAsyncComponent` candidates.
- Sequential `await`s for independent API calls that could use `Promise.all`.
- Routes imported eagerly in the router (`main.js`) when views are large: suggest `component: () => import('./views/X.vue')` so each page loads on demand.
- The same unfiltered data refetched on every filter change when it never depends on the filters.
- Stray `console.log` in hot paths (formatters called per row).

**Code reuse**:
- The same helper defined in several files (the scan's duplicate groups). Typical here: date, currency and percent formatters, status-class helpers, category/priority translators. Suggest one shared util or composable, and name the files that would use it. If bodies differ, say how (for example one parses date-only strings in local time and another does not): that is a bug risk, not just duplication.
- A computed or constant copy-pasted into many files (for example a `currencySymbol`). Check what it is used for: a symbol swapped by locale without converting the amount shows wrong numbers, which is a correctness bug worth ranking high.
- Query-parameter building repeated inside `api.js`, or views calling axios directly instead of going through `api.js`.
- Repeated loading/error/data-fetch boilerplate: a `useAsyncData`-style composable candidate.
- Repeated dropdown or modal open/close/blur logic across components.
- Near-duplicate components or table markup that differ only by columns.

**Structure**:
- Components over the size thresholds: suggest the specific seams to split on (a card, a table, a chart), not just "make it smaller".
- Options API sections mixed with `setup()`, or a mix of styles across the project. Do not recommend a style migration unless the file is also being changed.
- Props mutated directly; state that should be emitted up.
- Date parsing without validation.

## Report format

Start with a 2 to 3 line summary: files analyzed, files read in full, count of findings by priority. Then:

```
## High impact
### 1. <short title>  [performance | reuse | structure]
- Where: path/to/File.vue:123 (and other files if reuse)
- Problem: what the code does and why it costs something
- Fix: the concrete change, with a short before/after snippet when it helps
- Effort/risk: small | medium | large, and what could break

## Medium impact
...
## Low impact / nice to have
...
## Checked and fine
<one line on things looked at and not worth changing, so the user knows what was covered>
```

Prioritize by user-visible effect and by how many files a fix touches: a shared formatter that removes 8 copies outranks one component's inline style. Be honest about scale: this is a demo app with small in-memory datasets, so micro-optimizations that matter only at thousands of rows belong under "Low impact" with that caveat. If there is nothing worth fixing in an area, say so instead of padding.

Cite `file:line` for every finding (find line numbers with Grep). Do not quote more than a few lines of code per finding.

## After the report

Offer, without doing it: "Want me to apply the high-impact items? Vue file edits go through the vue-expert subagent." Follow the project rule that any comment-worthy non-obvious logic change gets a comment when edits are later made.
