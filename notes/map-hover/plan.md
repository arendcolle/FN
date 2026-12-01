# Map hover label and quiet clicks

Goal: hovering a dot or a count marker names it, and a click never moves the list and only moves the map when it has to. Replaces the D8 rule that every count marker opens a popup.

## Behaviour (approved table)

| Action | New |
|---|---|
| Hover a single dot (`people` layer) | Dot grows and its row gets `is-hot` as today, plus a label above the dot: name, then role or employer. Gone on mouseleave. Not when `narrow` matches. |
| Hover a count marker | Spots grow as today, plus the same label with `words()`. |
| Click a single dot | Popup next to the dot. No `jumpTo`, no list scroll. The row still gets `aria-current`. |
| Click a cluster marker | Ease to `getClusterExpansionZoom` at the cluster's coordinates, no popup. Jump when `reduced` matches. |
| Click a one-spot count marker | Popup listing everyone, as today. |
| Click a network row with a place | Popup; pan only when the dot is outside the view. No list scroll. |
| Phone width | Tap opens the popup and centres it, as today. |
| Enter on a cluster marker | Zooms in, then focus goes to the first new count marker inside that cluster, else the map canvas. Enter on a one-spot count opens the popup. Esc as today. |

## Changes, all in `src/lionet/web/static/map.js`

1. `tag(group, offset)` and `untag()`: one MapLibre `Popup` with `closeButton: false`, `closeOnClick: false`, `focusAfterOpen: false`, class `lionet-label`. Content reuses `lionet-popup__name text-label` and `lionet-popup__role text-small`. Its content box gets `pointer-events: none` inline, so the label never takes the hover from the dot under it. Skipped when `narrow` matches or when the click popup is already open for the same members.
2. The `people` mousemove and mouseleave handlers and the count marker mouseenter and mouseleave call `tag` and `untag`.
3. `pick()` loses `scrollIntoView`. Its only caller is `choose()`.
4. `popup()` keeps `jumpTo` only when `narrow` matches (its comment says the centring is for a phone-wide map). It calls `untag()`.
5. `render()` keeps the cluster id on the group. The count marker click calls `zoomIn(group, keyboard)` for a cluster and `choose(group)` for one spot. `keyboard` is `event.detail === 0`.
6. `zoomIn`: `easeTo` or `jumpTo` the expansion zoom. For a keyboard click, it registers an `idle` listener after the move starts, awaits `render()` (which now returns whether it built the buttons) and focuses the first on-screen button, other than the cluster's own, whose members all came from the cluster, else the canvas. `render()` clears the hover and the label of any button it removes while it is under the pointer, since a removed button gets no mouseleave; that covers the cluster click and a scroll-zoom under a marker.
7. `bind()`: `panTo` (no animation when `reduced`) only when `map.getBounds()` does not contain the dot, then `choose()`.
8. `draw()` calls `untag()` next to `opened?.remove()` and resets `under`, which moves up to `start()`.

## Notes

- `notes/e2e/design-system/DESIGN-NOTES.md:77`: the new MapMarker rule, saying it replaces D8's popup for clusters.
- `notes/e2e/design-system/STRINGS.md`: the count popup line applies to one spot only; add the hover label strings.
- `notes/e2e/design.md:181` and `notes/quality2/design.md:92`: the row pan and the Enter behaviour.
- Panel records, task files and research notes stay: they record what was decided or built then.

## Inputs the table does not mention

- A person with neither role nor employer: the label shows the name only.
- A spot whose people have no place: `words()` says "N people here".
- A cluster whose expansion zoom is above `clusterMaxZoom`: at 11 the source stops clustering, so it always splits.
- Hover a marker, then click it (cluster): the button goes away under the pointer; step 6 clears its hover and label.
- A row click for a dot inside a cluster: the popup opens at the dot's coordinates over the cluster marker, as today.
- A people-changed redraw while a label is open: step 8.
- Hovering the dot whose popup is open: no label on top of the popup.

## Check

Run the worktree's server on port 8767 against the local `var/` (no new search). In the built-in browser at 1440x900: every table row on `/people` and on a finished search page, with screenshots of the dot label, the count label, the popup after a dot click with the list not scrolled (`scrollTop` before and after), and the cluster zoom (zoom before and after). At 375 wide: a tap opens the popup and no label shows. Keyboard: Tab to a cluster marker, Enter, check `document.activeElement`. Then the whole Python suite.

## Not doing

- No change to `lionet.css`. `tests/test_results_page.py` pins it as a byte copy of the design system's `bundle.css` (version 15); a `lionet-label` class belongs in the design system first. The label reuses the popup classes.
- No change to the design system itself, outside this repo.
- No hover label on list rows, and no label at phone width.
- No focusable single dots, no spiderfy for one-spot counts.
- No change to how the popup looks or what it lists.
- No JS test: the suite has no browser.
