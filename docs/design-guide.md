# Design guide

Limits for the page and the slides. Most come from Google's published guidance. We use
its measurable rules, not the look of Material Design, which is made mainly for apps.

## Rules

| Rule | Limit | Source | Checked by |
|---|---|---|---|
| Contrast of text with what is behind it | 4.5 or more | [Material, accessibility](https://m1.material.io/usability/accessibility.html) | tests, Lighthouse |
| Meaning | Never by color alone | [Google style guide](https://developers.google.com/style/accessibility) | by eye |
| Colors in one chart | At least 14 apart in lightness (L*) | ours, for gray printers | tests |
| Height of fields and buttons | 48 px | [web.dev, tap targets](https://web.dev/articles/accessible-tap-targets) | tests |
| Space between them | 8 px or more | same | tests |
| Smallest text on the page | 11 px | Material's smallest label size, from secondary sources | tests |
| Smallest text on a slide | 8 pt | ours; Google's web guidance does not cover slides | tests |
| Main content appears (LCP) | 2.5 s or less | [web.dev, Web Vitals](https://web.dev/articles/vitals) | Lighthouse |
| Movement while loading (CLS) | 0.1 or less | same | Lighthouse |
| Response to a click (INP) | 200 ms or less | same | real use only |
| Link text | Makes sense on its own | [Google style guide](https://developers.google.com/style/accessibility) | tests |
| Lighthouse accessibility | 100 | ours; Google counts 90 as good | Lighthouse |
| Other Lighthouse scores | 90 or more | [Chrome](https://developer.chrome.com/docs/lighthouse/performance/performance-scoring) | Lighthouse |

## How they apply here

- **Inputs are on one row and actions on the next**, and both wrap on narrow screens.
- **Row names stay in view on narrow screens**, while the days scroll sideways. We kept
  one layout for every screen, because the chart is for comparing days.
- **Tables stay compact.** Google's
  [density guidance](https://m2.material.io/design/layout/applying-density.html) supports
  this for comparing a lot of information. It does not apply to controls.
- **Ratings have letters and "no data" has stripes**, as well as colors. Light bars
  have names where there is room, and times under each change. Twilight is usually too
  short for its name, and is the bar between SS and EENT or BMNT and SR.
- **The light drawing is also a table**, under "Times as a table", because a screen reader
  gets only a short description of a drawing.
- **Links are on titles**, not on "Link" or an address. Printouts add the address.
- **Letters have an edge only over stripes and on moonlight.** Lighthouse takes an edge
  for the color of the letters, and plain colors are clear without one.
- **The forecast and its effects have a slide each.** Together they need text of about
  5 pt, however few days there are.

Some of these Material pages are for older versions. We could not read all of the
current ones.

## Checking with Lighthouse

Start the app, then run this with a chart page's address. It needs Node.js and Chrome.

```sh
npx lighthouse "http://127.0.0.1:8000/?lat=43.6135&lon=-116.2035&time_zone=America/Boise&start=2026-12-22" --view
```

Automatic checks do not find every problem, so look at the page and the slides too.
