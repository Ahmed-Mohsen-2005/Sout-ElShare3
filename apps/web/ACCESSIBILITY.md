# Accessibility audit (WCAG 2.1 AA), web app

Issue #113. Audited 12 Dec 2026 on the branch stacked on #111 (all screens translated by #112).

## Method
- **Automated:** `e2e/a11y.spec.ts` runs axe-core (`@axe-core/playwright`, tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) on all 13 routes x English/Arabic x 1440/390 px (52 page views) on the seeded run. It fails on any critical or serious violation and attaches the full result to each test. `A11Y_DUMP=<file>` writes one summary line per page.
- **Keyboard (automated):** scenario tabs (arrow keys in both directions, Home, focus and panel link) and selecting a network agent with Enter, both in `e2e/a11y.spec.ts`; tab key model unit-tested in `src/lib/tabKeys.test.ts`.
- **Keyboard (manual, by reading and in the browser):** demo flow pages from DEMO.md (Overview, Live Run, Scenario Lab, Business Intelligence, Social Network, Decision Review, Reports).
- **Screen reader:** not run by a person yet. NVDA or VoiceOver passes on Overview, Live Run, Scenario Lab and Decision Reports in both languages are still to do (owner Abdo, before the final).

Run it: `cd apps/web && npm run build && npx playwright test a11y.spec.ts` (the API is started by the Playwright config).

## Results

| axe rule (impact) | before: page views / elements | after |
|---|---|---|
| color-contrast (serious) | 45 / 241 | 0 |
| label (critical) | 12 / 48 | 0 |
| select-name (critical) | 20 / 36 | 0 |
| scrollable-region-focusable (serious) | 9 / 9 | 0 |
| aria-hidden-focus (serious, found during the fixes) | – | 0 |
| moderate / minor | 0 | 0 |

After the fixes the scan reports **no violations of any impact** on the 52 page views.

### Contrast (text colour on white / page grey #fafafa / subtle grey #f5f5f5)

| token | colour | white | #fafafa | #f5f5f5 |
|---|---|---|---|---|
| --faint (before) | #8f8f8f | 3.23 | 3.10 | 2.97 |
| --faint (now) | #6b6b6b | 5.33 | 5.11 | 4.89 |
| --muted | #5f5f5f | 6.39 | 6.12 | 5.86 |
| --ink | #171717 | 17.93 | 17.18 | 16.44 |
| --brand | #0062d1 | 5.73 | 5.49 | 5.25 |
| --accent | #a35200 | 5.58 | 5.34 | 5.12 |
| interested text (DEC_TEXT, --yes) | #18794e | 5.41 | 5.18 | 4.96 |
| no text (DEC_TEXT, --no) | #ce2c31 | 5.21 | 4.99 | 4.78 |
| --sim | #6e56cf | 5.39 | 5.17 | 4.95 |

Bar fills (`DEC_COLOR`, e.g. #30a46c at 3.16) are graphics with a text alternative, never text. The network page used them as text colour; it now uses `DEC_TEXT`.

## What changed
- `--faint` darkened to #6b6b6b (all small captions and hints pass 4.5:1).
- Every form control has a name: Studio brief and scenario matrix (per row), Live Run idea, Settings, Business segment, Network community, audience compare selects.
- Horizontal scroll areas (tables) are focusable so keyboard users can scroll them.
- `DecisionBar` has a hidden text summary ("interested 32%, maybe 20%, no 48%", Arabic in Arabic); the legend is translated.
- `Prov compact` announces its label ("Derived"); the source stays in the tooltip.
- Shared `Tabs` / `TabPanel` (`src/components/Tabs.tsx`): WAI-ARIA tabs with roving tab stop, Left/Right in the reading direction (reversed in Arabic), Home/End, `aria-controls` / `aria-labelledby`. Used on Business Intelligence, Simulation Lab, Social Network and Live Run.
- Social Network: an **Agents table** under the graph lists every agent (community, initial and current decision, influenced-by count); each name is a button that selects the agent like a click on the graph. The graph region says where the table is.
- Live Run agent dots: one text summary of decisions for the whole grid; the dots are hidden from screen readers.
- Charts (price response, population distributions, segments, WTP distribution): a hidden data table with a caption; the SVG is hidden from screen readers and no longer focusable (`accessibilityLayer={false}`).
- Reduced motion: framer-motion follows the system setting (`MotionConfig reducedMotion="user"`), and CSS transitions and looping animations stop under `prefers-reduced-motion`.
- Focus: the global `:focus-visible` outline (brand blue, 2px) was already present and covers buttons, links, tabs and the drawer.

## Remaining items

| item | decision | owner |
|---|---|---|
| Screen reader passes (NVDA / VoiceOver), both languages | to do before the final | Abdo (M4) |
| Arabic phrases inside English text (class `ar`) have no `lang="ar"` | defer: axe does not flag it; do it with a shared `<Ar>` component after the final | M4 |
| React Flow graph canvas itself is not keyboard navigable | accepted: the Agents table is the equivalent (WCAG 1.1.1 / 2.1.1 via alternative) | M4 |
| Live Run activity feed announces nothing | defer: needs throttled `aria-live` per round, not per agent | M4 |
| Decision report HTML inside the Reports frame (server-made) | not scanned (sandboxed frame, excluded from axe). M1 to check headings, table headers, contrast and `lang`/`dir` in the generated report | M1 |
| Text that comes from API data (source names, fact labels) is English in Arabic mode | not an accessibility failure; tracked with #112 follow-ups | M1 / M2 |
