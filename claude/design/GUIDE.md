# Glass style guide

Glass is the standard look for HTML documents and previews. It copies native iOS/iPadOS 26
components: opaque inset grouped surfaces on the grouped background, the iOS 26 system colours,
SF Pro text styles, and Liquid Glass only on the floating layer. The stylesheet is `glass.css` in
this folder.

## When it applies

| Page | Theme |
|---|---|
| Previews, diary, trending, reports for me | Always dark: `<html class="dark">` |
| Reports others will open | Follows the system: no class |
| Jira, Confluence, GitHub, email drafts | Imitate the platform, not Glass |
| A preview whose subject is another look | Glass on the page chrome only |

## How to use it

- **Inline:** copy `glass.css` into the page's `<style>`, so the file works wherever it goes.
  Generators read it at build time; never link to it.
- **Page rules:** add only layout the page needs, written with the tokens below. Never hardcode
  colours, fonts or radii.
- **Wrapper:** put the content in `.wrap` (1180px, centred).

## Rules

- **Status is a symbol and a word:** write `.status[data-s]`. Never show a status as a pill,
  a coloured `.badge` or coloured text.
- **One colour, one meaning:** tint blue marks links and actions only. Status colours appear only
  in status symbols and in chart marks that show status.
- **Categories use their own hues:** languages, projects or kinds of work take `--cat1`…`--cat6`
  (indigo, teal, cyan, mint, brown, pink), in that order. Status colours (green, orange, red,
  yellow, and purple for merged) never mark a category.
- **Glass only floats:** `.glass` is for bars, sidebars, toolbars, popovers, sheets and floating
  buttons. Lists, cards, tables, tiles, callouts and code stay opaque.
- **Sentence case:** headers, section headers, labels, table headers, buttons and segments
  ("Recolher tudo"), as iOS does in Portuguese. No uppercase, no letter spacing, no mono overlines.
- **Brazilian Portuguese:** Portuguese copy is pt-BR (Compartilhar, arquivos, Ajustes, equipe).
- **One prominent button per view:** `.btn.primary` once; everything else gray or plain.
- **No hover tooltips:** iOS has none. Put extra information in a `.section-footer` or a row
  `.sub`; for more, add an `info.circle` button that opens a `.popover` on tap. `[data-tip]`
  survives for old pages only (hover, keyboard focus or `.show`).
- **No web idioms:** no hover underline on links (pointer hover dims them), no badges next to
  body text, no keycaps, no inline `code` chips in prose, no "‹ Back" text buttons.
- **Keyboard shortcuts:** write the symbols in order ⌃⌥⇧⌘ plus the key, as `<kbd>⌘⇧P</kbd>`.
- **Forms are lists:** label leading and value trailing in a `.list.grouped.form` row.
  Standalone filled fields only for search and for long text.

## Tokens

| Token | Use |
|---|---|
| `--label`, `--label2`, `--label3`, `--label4` | Text: primary, secondary, tertiary, quaternary |
| `--bg-grouped`, `--bg-grouped2`, `--bg-grouped3` | Page, cards and rows, nested blocks |
| `--sys-fill`, `--fill`, `--fill2`, `--fill3` | System fills, strongest to faintest |
| `--sep`, `--sep-opaque` | Hairline separators |
| `--tint` (= `--blue`) | Links, actions, selection |
| `--red` `--orange` `--yellow` `--green` `--mint` `--teal` `--cyan` | System colours |
| `--blue` `--indigo` `--purple` `--pink` `--brown` `--gray`…`--gray6` | System colours |
| `--font`, `--mono`, `--rounded` | SF Pro (Inter elsewhere), SF Mono, SF Rounded |
| `--r-card` | 26px: cards, lists, tables, code, diffs, callouts, standalone textarea |
| `--r-inner` (= `--r`) | `--r-card` − `--r-pad` (16): a block nested in a padded card |
| `--r-field` | Capsule: buttons, segments, search and single-line fields |
| `--cat1`…`--cat6` | Category hues: indigo, teal, cyan, mint, brown, pink |
| `--glass`, `--glass-line`, `--glass-shadow`, `--glass-blur` | Liquid Glass recipe |

Older names still work: `--bg --fg --muted --card --surface --line --line2 --primary --info
--accent --ok --warn --bad --violet --page --shadow --tint-to --tint-amt`. Prefer the iOS names.

## Text styles

`h1` is the Large Title (34 bold), `h2` Title 2 (22 bold), `h3` Headline (17 semibold), body 17.
Classes for the rest: `.t-large .t-title1 .t-title2 .t-title3 .t-headline .t-body .t-callout
.t-subhead .t-footnote .t-caption`.

## Components

| Class | What it is |
|---|---|
| `.status[data-s]` | Status symbol in its system colour + word in secondary text |
| `.list.grouped` > `.row` | Inset grouped list, 44px rows, inset hairlines |
| `.row` > `.title` (> `.sub`), `.value`, `.chev`, `.check` | Title, sub, value, chevron, tick |
| `.row` > `.icon[data-i][style="--c:…"]` | Settings icon: coloured 29px square, white glyph |
| `.section-header`, `.section-footer` | Footnote text above and below a list |
| `.kpis` > `.kpi` (`--c`) > `small`, `b` > `span`, `i` | Health card: label, value + unit, note |
| `.badge`, `.badges` | Neutral label (version, "Beta"); `--c` tints the text only |
| `.badge.count` | Red notification count |
| `.tabs` > `button.on` | Segmented control |
| `.btn`, `.primary`, `.plain`, `.destructive`, `.glass`, `.small` | Capsule buttons |
| `.btn.glass.icon[data-i]` | 44px icon-only glass circle; `data-i="back"` is the back button |
| `.tablewrap` > `table`, `td.num` | iPad grouped table for multi-column data |
| `.callout` (`--c`, `data-s`) > `b` | Tip card: symbol, bold title line, secondary body |
| `.timeline` > `li` > `time`, `.sub` | Event rows with time, dot and connector |
| `pre`, `code`, `kbd` | Code block, inline code, shortcut symbols |
| `.list.grouped.form` > `label.row` > `.title` + `input`/`select` | Form row: label, value |
| `.list.grouped.form` > `.row` > `textarea` | Multiline text view spanning the row |
| `input[type=search]`, standalone `textarea` | Filled capsule search; filled text area |
| `.field` > `span` + `input`/`select`/`textarea` | Old label-above field; prefer forms |
| `input.switch` | iOS switch (checkbox) |
| `details.disclosure`, `.accordion` > `details` | Disclosure rows; bare `details` is untouched |
| `.popover[popover]` | Glass popover opened by `popovertarget`, anchored below the button |
| `.sym[data-i]`, `.sym[data-s]` | Text-sized symbol, secondary (`--c`); `button.sym` tinted |
| `[data-tip]` | Legacy tooltip on hover, focus or `.show`; avoid in new pages |
| `.diff` > `header`, `.hunk`, `.l.add`/`.l.del` | File diff |
| `svg.spark` > `.area`, `.line`, `.dot` | Sparkline in the tint (or `--c`) |
| `.bars` > `i[style="--v:.6"][data-l]` | Bar chart, height 0–1, label below |
| `.donut[style="--a:52; --b:30"]` | Donut in percent; `--c1`, `--c2`, rest `--c3` (gray) |
| `.legend-row` > `span` > `i[style="--c:…"]` | Legend dots; gray when no `--c` |
| `.card`, `.card.lift`, `.glass`, `.eyebrow`, `.muted` | Card, hover tint, glass, overline, grey |

### Status

| `data-s` | Symbol | Colour |
|---|---|---|
| `done` | checkmark.circle.fill | green |
| `progress` | circle.lefthalf.filled | orange |
| `todo` | circle | tertiary label |
| `pending` | clock.fill | gray |
| `blocked` | exclamationmark.triangle.fill (as `warning`) | yellow |
| `review` | eye.circle.fill | indigo |
| `discussed` | bubble.left.fill | teal |
| `merged` | arrow.triangle.merge | purple |
| `warning` | exclamationmark.triangle.fill | yellow |
| `info` | info.circle.fill | gray |

```html
<span class="status" data-s="done">Done</span>
<span class="status" data-s="done" aria-label="Done"></span>  <!-- symbol only -->
```

### Lists

```html
<span class="section-header">Current sprint</span>
<div class="list grouped">
  <a class="row" href="…">
    <span class="title">VP-592 Migrate shadows <span class="sub">Emanuel · 2 h ago</span></span>
    <span class="status" data-s="progress">In progress</span><span class="chev"></span>
  </a>
  <div class="row">
    <span class="icon" data-i="bell" style="--c: var(--red)"></span>
    <span class="title">Alerts</span><input type="checkbox" class="switch" checked>
  </div>
</div>
<span class="section-footer">Tap a ticket to open it in Jira.</span>
```

Icons for `data-i`: `bell person calendar chart doc lock moon flag branch merge info check
star info.circle back`. The same `data-i` or `data-s` on a `.kpi small` adds its symbol to the
label.

### Forms

```html
<span class="section-header">Destination</span>
<div class="list grouped form">
  <label class="row"><span class="title">Ticket</span><input type="text" value="VP-592"></label>
  <label class="row"><span class="title">Environment</span>
    <select><option>Staging</option><option>Production</option></select></label>
  <label class="row"><span class="title">Notify team</span>
    <input type="checkbox" class="switch" checked></label>
</div>
<span class="section-header">Comment</span>
<div class="list grouped form">
  <label class="row"><textarea placeholder="Describe the tests"></textarea></label>
</div>
```

The input is borderless trailing text in secondary; the select shows its value and ⌃⌄ like an
iOS menu picker. Give each control an `aria-label` or wrap it in the row's `label`.

### Disclosure

```html
<details class="disclosure"><summary>Details</summary><p>Hidden until opened.</p></details>
```

### Symbols, info and back

```html
<i class="sym" data-i="star" aria-label="Stars"></i> 1,240
<button class="sym" data-i="info.circle" popovertarget="p1" aria-label="How it is computed">
</button>
<div id="p1" popover class="popover"><b>How it is computed</b>Points left ÷ daily average.</div>
<button class="btn glass icon" data-i="back" aria-label="Back"></button>
```

A popover opened from script needs its source to anchor: `p.showPopover({ source: button })`.

### Own CSS

Only the opt-in components are fully scoped: `.list.grouped` (with `.row`, `.title`, `.value`,
`.icon`, `.chev`, `.check`, `.form`) and `details.disclosure`/`.accordion`. Outside them,
`.list`, `.row`, `.title`, `.value`, `.icon` and bare `details` get no component style, apart
from a zero-weight flat reset on `button.row` and a pointer cursor on `a`/`button`/`label.row`.

Everything else in glass.css styles globally, so a page's own CSS must treat these as reserved:

- **Classes:** `.card`, `.glass`, `.wrap`, `.tablewrap`, `.tabs`, `.badge`, `.badges`, `.btn`,
  `.kpi`, `.kpis`, `.callout`, `.timeline`, `.diff`, `.field`, `.section-header`,
  `.section-footer`, `.eyebrow`, `.muted`, `.t-*`, `.bars`, `.donut`, `.spark`,
  `.legend-row`, `.modal-overlay`, `.accordion`.
- **Markers:** `[data-tip]`, `[data-i]`/`[data-s]` (they set `--sym`), `.status[data-s]`,
  `input.switch`, `.sym` with `data-i`, `data-s` or an inline `--sym`, `.badge.count`,
  `.popover[popover]`.
- **Elements:** `a`, `p`, `hr`, `h1`–`h3`, `table`/`th`/`td`, `code`, `pre`, `kbd`, text
  `input`, `textarea`, `select`, and `details > summary { cursor: pointer }`.

A custom glyph on `.sym` uses `data-i` or an inline `--sym` (`style="--sym: url(…)"`); a `.sym`
with neither stays unstyled. The marker rules keep a single-class weight, so a page's later
rule on `.sym`, `.badge` or `.popover` still wins.

## Motion

Surfaces animate with iOS-like easings (`--ease-out`, `--ease-in-out`, `--dur`); Reduce Motion
turns them off, and Reduce Transparency or Increase Contrast make glass opaque. For a sliding
segment, put `<span class="ind"></span>` first in `.tabs` and move it:

```js
const tabs = document.querySelector('.tabs'), ind = tabs.querySelector('.ind');
const move = b => { ind.style.left = `${b.offsetLeft}px`; ind.style.width = `${b.offsetWidth}px`; };
tabs.querySelectorAll('button').forEach(b => b.onclick = () => {
  tabs.querySelector('.on').classList.remove('on'); b.classList.add('on'); move(b);
});
requestAnimationFrame(() => move(tabs.querySelector('.on')));
```
