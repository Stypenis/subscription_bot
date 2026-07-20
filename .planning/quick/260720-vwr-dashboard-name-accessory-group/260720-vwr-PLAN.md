---
phase: quick-260720-vwr
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/styles.css
  - frontend/app.js
  - frontend/index.html
autonomous: true
requirements: [QUICK-260720-vwr]
must_haves:
  truths:
    - "A short subscriber name like 'Подписчик #3' is shown in full on the Dashboard, never truncated with an ellipsis."
    - "A long subscriber name wraps to 2 lines with all text visible instead of being clipped."
    - "The trailing date + status-badge stay vertically centered against the row whether the name is 1 or 2 lines tall."
  artifacts:
    - "frontend/styles.css contains a .dashboard-sub-row__accessory rule and .dashboard-sub-row__name with no ellipsis clipping."
    - "frontend/app.js wraps the date+badge markup in a .dashboard-sub-row__accessory element in both dashboard row renderers."
  key_links:
    - "The CSS class .dashboard-sub-row__accessory must exactly match the className string used in frontend/app.js."
    - "Cache-busting ?v= query and #build-marker text must be bumped together so the browser loads the new CSS/JS."
---

<objective>
Replace the ellipsis-truncation fix on the Dashboard subscriber rows (added in quick-260720-9sk, commit 13f7321) with a proper wrap-and-center fix, mirroring the established `.cabinet-card__accessory` precedent from quick-260717-1tb.

Purpose: The ellipsis approach hides a subscriber's identifying number (e.g. "Подписчик #3" → "Подписчи…"), defeating the purpose of the list. The user explicitly rejected it and asked for a real fix that never hides the name.

Output: `.dashboard-sub-row__name` wraps naturally (no clipping); date + status-badge grouped into a single `.dashboard-sub-row__accessory` flex child that centers against the full row height; cache-busting bumped 20260720h → 20260720i.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@frontend/styles.css
@frontend/app.js
@frontend/index.html

Precedent to mirror — `.cabinet-card__accessory` (frontend/styles.css ~line 970):
The cabinet subscriber-list rows fixed this exact class of bug (quick-260717-1tb) by grouping the trailing badge+chevron into one flex child so the group centers as a unit against the full two-line content block. Its rule body is:
`display: flex; align-items: center; gap: var(--space-sm); flex-shrink: 0;`

Current broken state — `.dashboard-sub-row__name` (frontend/styles.css ~line 1244) has `white-space:nowrap; overflow:hidden; text-overflow:ellipsis` (the three lines added in 9sk) on top of `flex:1; min-width:0`. The row (`.dashboard-sub-row`, ~line 1209) is `display:flex; align-items:center; gap:var(--space-sm)` with children: avatar (28px) + name + date + optional status-badge.

Two app.js renderers build `.dashboard-sub-row` markup:
- `renderDashboardListRow(item, options)` (~line 1267): avatar, name, optional `.dashboard-sub-row__date`, optional `.status-badge`.
- `renderSubscriberRow(item)` (~line 1426): avatar, name, `.dashboard-sub-row__date` (no badge).
</context>

<tasks>

<task type="auto">
  <name>Task 1: Restructure .dashboard-sub-row CSS — remove ellipsis, add scoped accessory group</name>
  <files>frontend/styles.css</files>
  <action>
In the `.dashboard-sub-row__name` rule (~line 1244), remove the three clipping properties added by quick-260720-9sk (`white-space:nowrap`, `overflow:hidden`, `text-overflow:ellipsis`) so the name wraps naturally across up to 2 lines. Keep `flex:1; min-width:0` and the existing font/color declarations unchanged.

Add a new scoped `.dashboard-sub-row__accessory` rule mirroring `.cabinet-card__accessory` exactly: `display:flex; align-items:center; gap:var(--space-sm); flex-shrink:0;`. Use a dashboard-scoped class (not the shared `.cabinet-card__accessory`) to match this codebase's deliberate-scoping convention — the same reasoning documented in the existing comment at ~line 1256 about `.dashboard-sub-row .status-badge` being scoped rather than global. Add a brief comment tying it to the CAB-ALIGN-01 / cabinet-card precedent.

Because the accessory now owns the horizontal spacing between date and badge via its `gap`, and the parent `.dashboard-sub-row` gap owns the spacing between name and accessory, remove the now-redundant `margin-left: var(--space-sm)` from BOTH `.dashboard-sub-row__date` and the `.dashboard-sub-row .status-badge` rule — leaving them in would double the gap between date and badge inside the accessory. Update the two explanatory comments so they no longer describe a margin-left fallback that no longer exists (state that spacing is now governed by the accessory's flex gap).
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && grep -n "dashboard-sub-row__accessory" frontend/styles.css && awk '/\.dashboard-sub-row__name \{/,/\}/' frontend/styles.css | grep -vc "text-overflow\|overflow: hidden\|white-space: nowrap" >/dev/null && ! awk '/\.dashboard-sub-row__name \{/,/\}/' frontend/styles.css | grep -q "text-overflow"</automated>
  </verify>
  <done>frontend/styles.css has a `.dashboard-sub-row__accessory` rule with the cabinet-card accessory properties; `.dashboard-sub-row__name` no longer contains any ellipsis/clip property but still has `flex:1; min-width:0`; the redundant `margin-left` is gone from `.dashboard-sub-row__date` and `.dashboard-sub-row .status-badge`.</done>
</task>

<task type="auto">
  <name>Task 2: Wrap date + badge in the accessory element in both app.js renderers</name>
  <files>frontend/app.js</files>
  <action>
In `renderDashboardListRow` (~line 1267): instead of appending the `.dashboard-sub-row__date` span and the `.status-badge` span directly to `li`, create one `var accessory = document.createElement("div"); accessory.className = "dashboard-sub-row__accessory";`. Append the date span to `accessory` when `options.metaPrefix` is present, and the badge span to `accessory` when `options.badge` is present (keep the existing conditional guards and textContent logic exactly as-is — only change the append target). After both conditionals, append `accessory` to `li` only if it has at least one child (`if (accessory.childNodes.length) li.appendChild(accessory);`) so name-only rows don't get an empty node.

In `renderSubscriberRow` (~line 1426): this row always has a date and no badge. Create the same `.dashboard-sub-row__accessory` div, append the existing `.dashboard-sub-row__date` span to it (unchanged textContent/duration logic), then append the accessory to `li`.

Do not change the avatar, name, or any data/text logic in either function — only move the date/badge nodes under the new accessory wrapper.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && test "$(grep -c 'dashboard-sub-row__accessory' frontend/app.js)" -ge 2 && node --check frontend/app.js</automated>
  </verify>
  <done>Both `renderDashboardListRow` and `renderSubscriberRow` create a `.dashboard-sub-row__accessory` element and append the date (and badge, where applicable) into it; `node --check frontend/app.js` passes; class string matches the CSS from Task 1.</done>
</task>

<task type="auto">
  <name>Task 3: Bump cache-busting version 20260720h → 20260720i</name>
  <files>frontend/index.html</files>
  <action>
Bump the cache-busting version from `20260720h` to `20260720i` in all three places in frontend/index.html: the stylesheet `<link ... href="/styles.css?v=20260720h">` (~line 12), the script `<script src="/app.js?v=20260720h">` (~line 529), and the `#build-marker` div text `build 20260720h` (~line 526). All three must end up identical at `20260720i` per the convention noted in the HTML comment at the top of the file.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && test "$(grep -c '20260720i' frontend/index.html)" -eq 3 && ! grep -q '20260720h' frontend/index.html</automated>
  </verify>
  <done>frontend/index.html references `20260720i` in exactly 3 places (link href, script src, build-marker text) and no longer contains `20260720h`.</done>
</task>

</tasks>

<verification>
- `grep -n "dashboard-sub-row__accessory" frontend/styles.css frontend/app.js` shows the class defined once in CSS and used in both app.js renderers.
- No ellipsis/clip property remains inside the `.dashboard-sub-row__name` rule.
- `node --check frontend/app.js` passes (no syntax error from the markup restructure).
- All three cache-bust markers read `20260720i`.
</verification>

<success_criteria>
On the Dashboard, "Подписчик #3" (and any longer real subscriber name) is always shown in full — it wraps to 2 lines when needed, never truncated with an ellipsis — and the trailing date + status-badge remain vertically centered against the row whether the name is 1 or 2 lines. No other screen or JS logic is affected.
</success_criteria>

<output>
Create `.planning/quick/260720-vwr-dashboard-name-accessory-group/260720-vwr-SUMMARY.md` when done.
</output>
