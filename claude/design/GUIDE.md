# Glass style guide

Glass is the standard look for HTML documents and previews: the [beUI](https://beui.dev/) theme
(Geist, blue primary, cyan accent, hairline borders) with translucent glass surfaces over a
blue/cyan glow. The stylesheet is `glass.css` in this folder.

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

## Tokens

| Token | Use |
|---|---|
| `--bg`, `--fg`, `--muted` | Page, text, secondary text |
| `--card`, `--surface`, `--glass` | Filled tile, opaque field, glass panel |
| `--line`, `--line2` | Row divider, panel border |
| `--primary`, `--accent` | Links and selection, highlights |
| `--ok`, `--warn`, `--bad`, `--info`, `--violet` | Status colours |
| `--font`, `--mono` | Geist, Geist Mono |
| `--r`, `--r-card` | 10px controls, 20px panels |

## Components

| Class | What it is |
|---|---|
| `.card`, `.glass` | Glass panel |
| `.kpis` > `.kpi` (`small`, `b`, `i`) | Stat tiles: label, gradient value, note |
| `.badge` (`--c`), `.badge.square`, `.badges` | Status pill, square chip, row of chips |
| `.tabs` > `.on` | Pill tabs |
| `.tablewrap` > `table`, `td.num` | Framed table, mono right-aligned numbers |
| `.callout` (`--c`) > `b` | Note with a coloured lead-in |
| `.timeline` > `li` > `time` | Event list with dots |
| `pre`, `code`, `kbd` | Code block, inline code, key or chip |
| `.field` > `span` + `input` | Labelled pill field |
| `details`, `details.plain` | Framed toggle, bare toggle |
| `.eyebrow`, `.muted` | Mono overline, secondary text |
