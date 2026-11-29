# Design system and site: how far apart they are

This note compares the Lionet design system (saved copy: `README.md`, `tokens.json`, `components/bundle.css`, `components/<Name>/README.md` and `preview.html`; written "DS" below) with the CSS, JS and HTML the site ships. It describes today's state only. `lionet.css` lines 1 to 154 are the same bytes as `bundle.css`, and 11 more lines are appended after them. `tokens.css` matches `tokens.json` on all 31 tokens and all 14 text styles. The site uses 3 classes the DS lacks (`lionet-page`, `lionet-debug`, `error`) and 16 DS classes it never emits. Staff pages show no Add, Skip, Undo, Network link or Person link yet. Nothing keeps the copies in step except a one-off restyle commit. Some DS rules are broken, mainly the error pages (they print tracebacks on staff pages) and the 12px map text.

Paths without a prefix are in `src/lionet/web/` of this worktree (no uncommitted changes under `src/lionet/web`). DS files are cited as `DS:<file>`.

## 1. Is the site CSS the DS CSS?

### lionet.css against bundle.css

`diff` of the two files reports only added lines. Nothing in lines 1 to 154 differs, and the first line (a comment, `static/lionet.css:1`) is already the same in `DS:components/bundle.css`. There is no extra header. The only difference is this block appended at `static/lionet.css:155-165`, which carries its own comment saying these are "candidates to move into the design system" (`static/lionet.css:156`).

| lionet.css line | Rule | DS has it? |
| --- | --- | --- |
| 157 | `.lionet-page` (top rule, page padding) | No |
| 158 | `.lionet-debug` (debug page padding) | No |
| 159 | `.lionet-switch a` (link styling in the switch) | No (DS styles `.lionet-switch button`, `static/lionet.css:92`) |
| 160 | `.lionet-switch a[aria-current="page"]` (ink fill) | No (DS uses `button[aria-pressed="true"]`, `static/lionet.css:93`) |
| 161 | `.lionet-map .lionet-marker--count { cursor: pointer }` | No |
| 162 | `.lionet-marker--count.is-hot` (28px count marker) | No (DS has `.lionet-marker--big`, `static/lionet.css:98`, for single dots only) |
| 163 | `.maplibregl-popup-content { max-height: 30vh; overflow-y: auto }` | No (DS sets radius and padding at `static/lionet.css:101`) |
| 164 | `.lionet-popup__role + .lionet-popup__name` (gap between people) | No |
| 165 | `.lionet-source__text mark { scroll-margin-top: 30vh }` | No (DS rule is `static/lionet.css:125`) |

### tokens.css against tokens.json

`tokens.css` line 1 says it is "Generated from the Lionet design system's tokens.json" (`static/tokens.css:1`). A script comparison found no difference:

- 14 colour tokens, 9 spacing tokens, 3 radius tokens and 5 layout tokens match `DS:tokens.json` value for value (`static/tokens.css:15-45`). `--on-ink` is `var(--ground)`, as `{ground}` in the JSON (`static/tokens.css:18`).
- The 3 font family strings match (`static/tokens.css:46-48`).
- All 14 `text-*` classes match size, line height, weight, family and letter spacing (`static/tokens.css:51-64`).
- `tokens.css` has no variable that `tokens.json` lacks.
- The two `unicode-range` strings in the DS README appear verbatim in `tokens.css`. It has 10 `@font-face` rules (`static/tokens.css:3-12`) for the 10 woff2 files, and the sha256 of all 10 files in `static/fonts/` equals the DS README table. `tokens.json` itself lists only the 5 latin files; the 5 latin-ext files come from the README.
- Three OFL licence files sit in `static/fonts/` next to the fonts.

## 2. Classes: site against DS

I took every class the site writes in `class_=`, `body_class`, `className`, `classList` and `querySelector` calls in `app.py`, `html.py` and `static/map.js`, and every class selector in `bundle.css` and `tokens.css`.

### Used by the site but not defined by the DS

| Class | Where | What it does |
| --- | --- | --- |
| `lionet-page` | `app.py:78`, `app.py:161-162` | Wrapper with a top rule and padding on the error pages and the Recent searches section (`static/lionet.css:157`). |
| `lionet-debug` | `html.py:117` | Body class on every debug page (`static/lionet.css:158`). |
| `error` | `app.py:284` | Chip edit error on the debug page. No CSS defines it, so the message is unstyled. |

### Defined by the DS and used by the site

`lionet-app` (`app.py:438`, through `body_class`), `lionet-header`, `lionet-logo`, `lionet-nav` (`html.py:111-115`), `lionet-search`, `lionet-search__field`, `lionet-input`, `lionet-error` (`app.py:136-143`), `lionet-btn`, `lionet-btn--dark` (`app.py:142`, `app.py:404`), `lionet-section` (`app.py:161`, `app.py:381`), `lionet-card`, `lionet-card__name`, `lionet-card__role`, `lionet-card__ties` (`app.py:373-378`), `is-hot` (`static/map.js:43`, `static/map.js:50`), `lionet-quote`, `lionet-quote__cite` (`app.py:352-353`), `lionet-status`, `lionet-status__bar` (`app.py:424`), `lionet-notice`, `lionet-notice--failed`, `lionet-notice__title` (`app.py:400-411`), `lionet-recent`, `lionet-recent__meta`, `lionet-recent__meta--running`, `lionet-recent__meta--failed` (`app.py:149-161`), `lionet-results`, `lionet-results--no-map`, `lionet-results__list` (`app.py:431-434`), `lionet-switch` (`app.py:430`), `lionet-map` (`app.py:432`), `lionet-marker`, `lionet-marker--count` (`static/map.js:112`), `lionet-popup__name`, `lionet-popup__role` (`static/map.js:69`, `static/map.js:72`), `lionet-source`, `lionet-source__title`, `lionet-source__url`, `lionet-source__text` (`app.py:610-613`), and all 14 `text-*` classes.

`maplibregl-popup-content` is a MapLibre class the DS restyles (`static/lionet.css:101`). The site gets it from MapLibre, not from its own HTML.

### Defined by the DS and never used by the site

| Class | DS part | Why unused today |
| --- | --- | --- |
| `lionet-btn--add` | Button | No Add action exists (no route besides search, rerun and read pages). |
| `lionet-btn--quiet` | Button | No Skip action. |
| `lionet-link` | Button | No Undo. |
| `lionet-card__acts` | PersonCard | Cards have no buttons (`app.py:373-379`). |
| `lionet-done` | PersonCard | No "Added to your network" state. |
| `lionet-card--skipped`, `lionet-skipline` | PersonCard | No Skipped state. |
| `lionet-claim`, `lionet-claim__what` | Claim | No Person page. |
| `lionet-row`, `lionet-row__name`, `lionet-row__role`, `lionet-row__ties`, `lionet-row__meta` | NetworkRow | No Network page. |
| `lionet-marker--big` | MapMarker | The site grows a single dot with MapLibre feature state (`static/map.js:44`) and a count marker with `.is-hot` (`static/lionet.css:162`). |
| `lionet-popup` | MapMarker | The site's popup is MapLibre's own box; only the two inner span classes are used (`static/map.js:65-78`). |

The DS has a `Cover` preview (`DS:components/Cover/preview.html`) with no README and no classes of its own in `bundle.css`. It is DS decoration, not a site part.

## 3. Components: use on staff pages and markup match

"Match" means the site's tags and classes equal the DS `preview.html` for the same part.

| Part | On a staff page today? | Match with preview |
| --- | --- | --- |
| Button | Dark only: Search on Ask and results pages (`app.py:142`), Try again on the stopped notice (`app.py:404`). | Same classes (`lionet-btn lionet-btn--dark text-control`). Add, Quiet and Link are never emitted. |
| Claim | No page. A Person page does not exist. | n/a |
| Header | Every staff page (`html.py:111-116`). | Different. Site has one link, Search. DS preview and README have two, Search and Network. Network has no route. |
| MapMarker | Results page, `static/map.js`. | Mostly. Paint values match: radius 7 and 10, stroke 2, accent fill, raised stroke (`static/map.js:104-106`). Count marker is `span.lionet-marker.lionet-marker--count.text-label` as in the preview (`static/map.js:112`). Differs: hover size on count markers uses `.is-hot` and a site-only rule (`static/lionet.css:162`) instead of `lionet-marker--big`; the narrow-screen popup is MapLibre's box with no `.lionet-popup` wrapper (`static/map.js:78`). Fit padding 64 and max zoom 11 match (`static/map.js:35`). |
| NetworkRow | No page. | n/a |
| Notice | Results page when the search stopped or found nobody (`app.py:395-412`). | Same structure and classes. Site wraps the Try again button in a `form` posting the question (`app.py:403-405`). Sentence text differs from the preview's example by design. |
| PersonCard | Results page (`app.py:369-379`). | Partly. Site emits `article.lionet-card[data-person]`, name `h3`, role `p`, ties `p`, quote. Differences: the name is plain text, not a link to a Person page (`app.py:374`; preview has `<a>`); no `lionet-card__acts` with Add and Skip; no Added or Skipped states; `data-person` is site-only, used by `static/map.js:25`. Ties line shows at most three organizations then "+N more" (`app.py:317-323`), as specified. "location not found" is written when no place exists (`app.py:371`). |
| Quote | Inside every card (`app.py:345-354`). | Same tags and classes. The site uses curly marks, as the preview does. |
| RecentSearches | Ask page (`app.py:156-163`). | Same `h2.lionet-section` and `ul.lionet-recent > li > a + span`. The site wraps them in `section.lionet-page`, which the preview lacks and the DS CSS does not define. |
| ResultsLayout | Results page (`app.py:429-435`). | Order matches (switch, list, map). The switch element differs, see ViewSwitch. `lionet-app` is on `body` (`app.py:438`). |
| SearchBox | Ask and results pages (`app.py:132-144`). | Same tags, classes, `aria-invalid` and `aria-describedby`. The form carries `method="post" action="/searches"`. Rows are 1, or 3 when the question is over 80 characters (`app.py:136`). |
| SectionHeading | Results page, with the counts (`app.py:381`), and "Recent searches" (`app.py:161`). | Same: `h2.lionet-section.text-label` plus a `span` with the count. |
| SourceText | Source page (`app.py:604-615`). | Same tags and classes (`div.lionet-source > h1, p, pre > mark#quote`). |
| StatusLine | Results page while queued or running (`app.py:424`). | Identical markup. It shows only "Searching…", with no count, which the DS README allows "until live updates exist". |
| Table | Debug pages only (`app.py:473-523`, `html.py:77-82`). | Bare `table`, `th`, `td`, `pre`, as the DS says. |
| ViewSwitch | Results page (`app.py:427-430`). | Different. DS: `div.lionet-switch[role=group]` with two `button[aria-pressed]`. Site: `nav.lionet-switch[aria-label=View]` with two `a[href][data-view][aria-current=page]`, and `/searches/{id}/map` is a separate route (`app.py:702-704`). `static/map.js:7-15` flips `data-view` and `aria-current`, not `aria-pressed`. The DS `.lionet-switch button` rules (`static/lionet.css:92-93`) match nothing on the site. |

## 4. DS written rules checked against the site

Rules that hold are not repeated. Rules about Add, Skip, Added, Undo, network and Person pages cannot be broken yet because those parts do not exist.

### Rules the site breaks

| Rule (quoted from `DS:README.md` or a part README) | Breaking code |
| --- | --- |
| "Lionet's pipeline stays out of staff pages … exception names and tracebacks" and Notice: "Staff never see technical details: no exception names, tracebacks or step names." | A 500 renders `error_page("Server error", error)` with the full redacted traceback inside the staff header and `lionet-page` (`app.py:832`, `app.py:78`). A test requires it (`tests/test_web.py:376-384`). |
| "Say what happened and what to do next." | The 404 and 403 pages show only a status code or "Refused" with one raw sentence, and no next step (`app.py:78`, `app.py:92`, `app.py:817`). The 404 title is the number, for example "404". |
| "Nothing staff read is under 13px." | The MapLibre map font is 12px (`.maplibregl-map{font:12px/20px …}` in `static/maplibre-gl.css`, minified on one line). The compact attribution (`static/map.js:23`) and zoom control inherit it. No `lionet.css` rule changes it. |
| "Every control shows a 2px solid ink focus ring" | Count markers are clickable `div`s with no `tabindex` or role, so keyboard users cannot reach them (`static/map.js:109-117`). Single dots are canvas features (`static/map.js:104`). |
| Header: "shows Lionet and the two staff links, Search and Network, on every staff page." | One link only (`html.py:113`). |
| PersonCard: name is "a link to the Person page". | Name is plain text (`app.py:374`). |
| ViewSwitch: "`aria-pressed` on the two buttons" and "`map.js` flips `data-view` and `aria-pressed`." | Links with `aria-current`; `static/map.js:12` sets `aria-current`. |
| README Spacing: "every padding in `bundle.css` uses [space tokens]". | `.lionet-source__text mark` uses `padding: 0 2px` (`static/lionet.css:125`). This line is also in `bundle.css`, so the DS breaks its own rule. |
| README Type: "`bundle.css` never sets font size, line height, weight or family, except … `body`, `th`, `td` and `pre`". | `.lionet-link { font: inherit }` (`static/lionet.css:42`) and `.lionet-quote__cite { font-style: normal }` (`static/lionet.css:64`). Both are in `bundle.css` too. |
| "The only output is people with evidence." / "ranks". | `/api/searches/{id}/geo` returns `rank`, `section`, `date_method`, `quote` and `source_page` for every dot (`app.py:462-467`). `static/map.js` shows none of them, but the browser fetches them (`static/map.js:86`). |

### Rules the site follows (checked)

- No `/debug` link on a staff page: `html.py:111-116` has none, and a test checks it (`tests/test_web.py:202-218`).
- Voice: no exclamation mark, "please" or "successfully" in `app.py`. Recent-search dates are words (`app.py:121-129`). Counts such as "5 people · today" (`app.py:152`).
- Quote: upright, quote marks added, inner double quotes turned single, cut at 240 characters with "…" (`app.py:347-350`). Dates as words or "date unknown" (`app.py:334-342`).
- Colour: `accent` appears only at `static/lionet.css:38`, `51`, `58`, `97`. No gradients. Shadows only on the picked card ring (`static/lionet.css:51`), the marker ring (`static/lionet.css:97`), the DS popup (`static/lionet.css:100`, unused) and MapLibre's own popup shadow.
- States: failed shows "This search stopped" plus Try again; empty shows "No people found" and the count of sources read (`app.py:395-412`); the map is hidden through `lionet-results--no-map` (`app.py:434`); the form error sits under the field (`app.py:139`); no Recent searches section when none exist (`app.py:161-162`).
- Focus and current page: `:focus-visible` rule at `static/lionet.css:12`; `aria-current="page"` on the nav link (`html.py:113`); `aria-current="true"` on the picked card (`static/map.js:61`).
- Motion: only the bar animation and the 120 ms border change (`static/lionet.css:49`, `70`); reduced motion stops the bar (`static/lionet.css:72`) and uses instant scroll (`static/map.js:62`).
- Layout: gutters (`static/lionet.css:3`, `143`), 900px breakpoint in CSS and in `matchMedia` (`static/map.js:3`), `lionet-app` on `body` (`app.py:438`), `lionet-results--no-map` list width (`static/lionet.css:139`).
- Fonts are served from `/static`, no CDN. The CSP is `default-src 'self'` (`app.py:57-60`).
- Recent searches newest first: `ORDER BY created_at DESC` (`src/lionet/store.py:115`).

## 5. How the site CSS is kept in step

Nothing keeps it in step today.

- There is no script that copies or generates `tokens.css` from `tokens.json`, or `lionet.css` from `bundle.css`. `scripts/` holds `gold`, `seeds` and `vendor_map.py` only.
- The only link is a comment: `tokens.css` says it was generated from the DS tokens (`static/tokens.css:1`). `lionet.css:1` names no source, and `lionet.css:156` says the appended block is a set of candidates to move into the DS.
- The CSS was copied once, in commit `cc82115` ("Style the staff pages with the Lionet design system", 2026-11-05). `git log` shows no later change to `lionet.css` or `tokens.css`.
- No test compares the site with the DS. `tests/test_web.py:308` only checks that `/static/lionet.css` returns 200. Tests assert some class names and strings, for example `lionet-card`, `text-year`, `lionet-results--no-map` (`tests/test_web.py:259-296`).
- The repo's `notes/` folder has no sync note. The restyle plan and brief (`plan.md`, `restyle-brief.md`) are untracked files in the main checkout's `notes/design/`, not in this worktree. They assign "tokens.css generated from tokens.json" and "lionet.css built from bundle.css" to a "Restyle session" (`notes/design/plan.md:125-127` in the main checkout).
- `notes/mvp0/architecture.md:92` lists `lionet.css` among the static files and does not mention the DS.

## 6. Vocabulary a designer has

Names only, from `tokens.json` and `static/tokens.css`.

- Colour tokens (14): `ground`, `raised`, `ink`, `on-ink`, `muted`, `rule`, `rule-strong`, `field`, `accent`, `on-accent`, `running`, `running-track`, `failed`, `map-ground`.
- Spacing tokens (9): `space-1`, `space-2`, `space-3`, `space-4`, `space-5`, `space-6`, `space-7`, `space-8`, `space-12`. There is no `space-9`, `space-10` or `space-11`.
- Radius tokens (3): `radius-sm`, `radius-md`, `radius-lg`.
- Layout tokens (5): `list-width`, `search-width`, `notice-width`, `narrow-list-width`, `measure`. The site also defines `--lionet-gutter` (`static/lionet.css:3`, `143`).
- Font families (3): `--font-serif` (Source Serif 4), `--font-sans` (IBM Plex Sans), `--font-mono` (IBM Plex Mono).
- Serif styles: `text-logo`, `text-name`, `text-title`, `text-quote`, `text-popup`.
- Sans styles: `text-body`, `text-strong`, `text-control`, `text-switch`, `text-meta`, `text-meta-strong`, `text-small`, `text-label`.
- Mono style: `text-year`.
- Component classes in `bundle.css`: `lionet-header`, `lionet-logo`, `lionet-nav`, `lionet-search`, `lionet-search__field`, `lionet-input`, `lionet-error`, `lionet-btn` (`--add`, `--dark`, `--quiet`), `lionet-link`, `lionet-section`, `lionet-card` (`__name`, `__role`, `__ties`, `__acts`, `--skipped`), `lionet-done`, `lionet-skipline`, `lionet-quote` (`__cite`), `lionet-status` (`__bar`), `lionet-notice` (`__title`, `--failed`), `lionet-recent` (`__meta`, `--running`, `--failed`), `lionet-switch`, `lionet-map`, `lionet-marker` (`--big`, `--count`), `lionet-popup` (`__name`, `__role`), `lionet-claim` (`__what`), `lionet-row` (`__name`, `__role`, `__ties`, `__meta`), `lionet-source` (`__title`, `__url`, `__text`), `lionet-results` (`__list`, `--no-map`), `lionet-app`, and the state class `is-hot`.
- States by attribute: `aria-current="page"` (nav, switch), `aria-current="true"` (picked card), `aria-invalid="true"` (field), `aria-pressed` (DS switch buttons), `data-view="list|map"`.
- Breakpoint: 900px, hard-coded in `bundle.css` (`static/lionet.css:132`, `142`).
