"""The HTML of each design-system part: search box, recent searches, person card, network row, filter bar and notices."""
from datetime import date
from urllib.parse import parse_qsl, urlencode

from lionet.contracts import (
    AsideGroup,
    BackLink,
    CardView,
    ClaimView,
    CompareRow,
    CompareValue,
    CompareView,
    ContactView,
    FactGroup,
    FoldView,
    ImportPreview,
    ImportRow,
    LastView,
    ListPlace,
    LookupView,
    NetworkFilter,
    OrgView,
    PersonView,
    ProfileView,
    ReasonView,
    Search,
    SummaryRow,
    TitlesView,
    WhyView,
    name_key,
)
from lionet.present import (
    FIELDS,
    FOLD_SHOWN,
    OLD_LINE,
    RESULTS_STEP,
    UNKNOWN_DATE,
    cut,
    days_ago,
    plural,
)
from lionet.store import fold
from lionet.web.html import Safe, h, page

NETWORK_STEP = 200
NOUN = {"email": "email address", "phone": "phone number"}


def error_page(title: str, text: str) -> str:
    return page(title, h.div(h.h1(title, class_="text-title"), h.pre(text), class_="lionet-page"))


def reading_line(read: tuple[str | None, str | None] | None) -> Safe | None:
    """How Lionet read the question: the Required words, then ' · ' and the Wished words; None without either."""
    required, wished = read or (None, None)
    if not (required or wished):
        return None
    return h.p(h.span(required) if required else None, h.span(f" · {wished}" if required else wished) if wished else None,
               class_="lionet-search__read text-small")


def search_box(question: str = "", message: str | None = None, read: tuple[str | None, str | None] | None = None) -> Safe:
    """The question box and its Search button; message is a refused question, shown under the box and read the
    Required and Wished words of how Lionet read it, shown after the button."""
    return h.form(
        h.div(
            h.textarea(question, name="question", rows="3" if len(question) > 80 else "1", class_="lionet-input text-body",
                       placeholder="Flemish experts in 6G research near New York", aria_label="Question",
                       aria_invalid="true" if message else None, aria_describedby="question-error" if message else None),
            h.p(message, class_="lionet-error text-small", id="question-error") if message else None,
            class_="lionet-search__field",
        ),
        h.button("Search", type="submit", class_="lionet-btn lionet-btn--dark text-control"),
        reading_line(read),
        method="post", action="/searches", class_="lionet-search",
    )


def recent_meta(search: Search, people_count: int, today: date) -> Safe:
    if search.status in ("queued", "running"):
        return h.span("Searching…", class_="lionet-recent__meta lionet-recent__meta--running text-meta-strong")
    if search.status in ("failed", "interrupted"):
        return h.span("Failed", class_="lionet-recent__meta lionet-recent__meta--failed text-meta-strong")
    return h.span(f"{plural(people_count, 'person', 'people')} · {days_ago(search.created_at, today)}",
                  class_="lionet-recent__meta text-meta")


def recent_list(searches: list[Search], counts: dict[str, int], today: date) -> Safe:
    """The searches as RecentSearches rows; counts holds people per search."""
    return h.ul([h.li(h.a(cut(s.question, 200), href=f"/searches/{s.id}", class_="text-body"),
                      recent_meta(s, counts.get(s.id, 0), today)) for s in searches], class_="lionet-recent")


def orgs_line(found: list[OrgView], more: int) -> list[object]:
    """The organizations as 'KU Leuven 2008–2013', joined by ' · ', then '+2 more' for the rest."""
    parts: list[object] = []
    for org in found:
        parts += [" · " if parts else None, org.org, [" ", h.span(org.years, class_="text-year")] if org.years else None]
    return parts + ([f" · +{more} more"] if more else [])


def notice(search: Search, read: int) -> Safe:
    """What the page says instead of people: that the search stopped before it found anyone, with Try again, or that
    it found nobody.

    read is the number of sources the search's lanes looked at.
    """
    if search.status in ("failed", "interrupted"):
        return h.div(
            h.h2("This search stopped", class_="lionet-notice__title text-title"),
            h.p("Lionet ran into a problem before it found anyone. Your question is kept, so Try again runs it once more.",
                class_="text-body"),
            h.form(h.input(type="hidden", name="question", value=search.question),
                   h.button("Try again", type="submit", class_="lionet-btn lionet-btn--dark text-control"),
                   method="post", action="/searches"),
            class_="lionet-notice lionet-notice--failed",
        )
    what = (f"Lionet read {plural(read, 'source', 'sources')} and found nobody with a Belgian tie for this question."
            if read else "Lionet found no sources for this question.")
    return h.div(h.h2("No people found", class_="lionet-notice__title text-title"),
                 h.p(what, " A broader topic or a wider area may find more.", class_="text-body"), class_="lionet-notice")


def status_line(people: int, looking: bool = False) -> Safe:
    """The StatusLine while a search runs: 'Searching…', then how many people it found so far; while it looks up
    missing facts, those words."""
    words = f"Searching… {plural(people, 'person', 'people')} so far" if people else "Searching…"
    words = "Looking up missing facts…" if looking else words
    return h.p(h.span(words), h.span(class_="lionet-status__bar"), class_="lionet-status text-strong")


def status_note(text: str, button: str, question: str) -> Safe:
    """The StatusLine note over the people of a search that ended with a problem; the button posts the question again."""
    return h.div(
        h.p(text, class_="text-strong"),
        h.form(h.input(type="hidden", name="question", value=question),
               h.button(button, type="submit", class_="lionet-btn lionet-btn--quiet text-control"),
               method="post", action="/searches"),
        class_="lionet-status-note",
    )


def person_href(person_id: str, search_id: str | None, shown: int, key: str | None, origin: str) -> str:
    """The Person page's URL from a search's card: the search, the shown count when not 20, the card and the origin."""
    query = {"search": search_id, "shown": str(shown) if search_id and shown != RESULTS_STEP else None,
             "card": key if search_id else None, "from": origin}
    return f"/people/{person_id}?{urlencode({k: v for k, v in query.items() if v})}"


def with_back(href: str, back: str | None) -> str:
    """The href with back=<page> added to its query, before any anchor; the href itself when back is None."""
    if not back:
        return href
    target, mark, anchor = href.partition("#")
    return f"{target}{'&' if '?' in target else '?'}{urlencode({'back': back})}{mark}{anchor}"


def person_card(view: PersonView, search_id: str | None = None, acts: object = None, card_id: str | None = None,
                reason: ReasonView | None = None, fit: str | None = None, shown: int = RESULTS_STEP,
                back: str | None = None, aside: ReasonView | None = None, old: int | None = None) -> Safe:
    """The person's card: the name linking to their page, role and place, the line that set the person aside, the
    reason line, the tie and place line, the old-record line and the combined line.

    search_id is the search the card shows on and shown its shown count, which the Person page links back to; acts
    follow the combined line; back is the page the source links return to; old is the year of an old first record.
    """
    key = card_id.removeprefix("card-") if card_id else None
    href = person_href(view.person_id, search_id, shown, key, "card")
    before, _, after = OLD_LINE.partition("{year}")
    combined = h.p(h.a(f"Combined from {view.records} records", href=f"{href}#sources"),
                   class_="lionet-card__combined text-small") if view.records > 1 else None
    return h.article(
        h.h3(h.a(view.name, href=href), class_="lionet-card__name text-name"),
        h.p(role_line(view), class_="lionet-card__role text-body") if role_line(view) else None,
        h.p(aside.text, " · ", h.a(aside.source, href=with_back(aside.href, back), class_="lionet-card__source"),
            class_="lionet-card__fit text-small") if aside else None,
        h.p(reason.text, " · ", h.a(reason.source, href=with_back(reason.href, back), class_="lionet-card__source"),
            class_="lionet-card__reason text-body") if reason else None,
        h.p(fit, class_="lionet-card__fit text-small") if fit else None,
        h.p(before, h.span(str(old), class_="text-year"), after, class_="lionet-card__fit text-small") if old else None,
        combined,
        acts,
        class_="lionet-card", id=card_id, data_person=view.person_id,
    )


def why_block(why: WhyView) -> Safe:
    """The Person page's why block: the reason without its source, the tie in words and the place, one line each."""
    lines = [why.reason.text if why.reason else None, why.tie, why.place]
    return h.section(h.h2("Why for this search", class_="lionet-section text-label"),
                     h.ul([h.li(line) for line in lines if line], class_="lionet-why__lines text-body"), class_="lionet-why")


def results_href(search_id: str, shown: int, skipped: bool, view: str = "list", group: str | None = None,
                 group_shown: int = RESULTS_STEP) -> str:
    """The URL of the results page with a shown count other than the first step, the skipped people, the view and the
    opened set-aside group with its own shown count."""
    query = urlencode({k: v for k, v in (("shown", str(shown) if shown != RESULTS_STEP else None),
                                         ("skipped", "1" if skipped else None), ("group", group),
                                         ("group_shown", str(group_shown) if group and group_shown != RESULTS_STEP else None))
                       if v})
    path = f"/searches/{search_id}" + ("/map" if view == "map" else "")
    return f"{path}?{query}" if query else path


def aside_group(group: AsideGroup, cards: list[Safe], more: Safe | None, opened: bool) -> Safe:
    """One SetAside group: its title and count, closed unless opened, then its cards and Show more; the count is
    left out when nobody in it is left."""
    return h.details(
        h.summary(h.span(group.title, class_="lionet-aside__title"),
                  [" ", h.span(f"{group.count:,}", class_="lionet-aside__count text-meta")] if group.count else None,
                  class_="text-body"),
        cards, more, class_="lionet-aside", data_group=group.key, open=opened)


def match_line(match: PersonView, back: str | None = None) -> Safe:
    return h.p("Same name as ", h.a(match.name, href=with_back(f"/people/{match.person_id}", back)), " in your network",
               class_="lionet-card__match text-body")


def match_facts(match: PersonView) -> Safe | None:
    """What Lionet knows of a same-name network person: role, employer, place and the day added; None when it knows none."""
    line = facts_line(role_line(match), f"added {match.added}" if match.added else None)
    return h.p("In your network: ", line, class_="lionet-card__match text-body") if line else None


def result_card(card: CardView, search_id: str, here: str, shown: int = RESULTS_STEP) -> Safe:
    """The card in its state: Add and Skip, the same-name buttons, the added line with its note, or the skipped line.

    here is the results page URL the forms return to and shown its shown count; a network card has no buttons, an
    Undo shows when given.
    """
    view, card_id = card.person, f"card-{card.key}"
    anchored, action = f"{here}#{card_id}", f"/searches/{search_id}/people/{card.key}"
    if card.state == "skipped":
        words = f"Skipped {view.name}"
        line = (undo_form(card.undo_event, words, "lionet-skipline text-body", anchored) if card.undo_event
                else h.p(words, class_="lionet-skipline text-body"))
        return h.article(line, class_="lionet-card lionet-card--skipped", id=card_id)
    quiet = "lionet-btn lionet-btn--quiet text-control"
    skip = post_form(f"{action}/skip", "Skip", quiet, here)
    acts = None
    if card.state == "new":
        acts = h.div(post_form(f"{action}/add", "Add", "lionet-btn lionet-btn--add text-control", here), skip,
                     class_="lionet-card__acts")
    elif card.state == "name_match":
        acts = [match_line(card.match, anchored), match_facts(card.match),
                h.div(post_form(f"{action}/same", "Same person", quiet, here, match=card.match.person_id),
                      post_form(f"{action}/new", "Add as new", quiet, here, match=card.match.person_id), skip,
                      class_="lionet-card__acts")]
    elif card.state == "added":
        note = None
        if card.note and card.note_href:
            note = [h.span("·", class_="text-body"), h.a(card.note, class_="text-body", href=with_back(card.note_href, anchored))]
        elif card.note:
            note = h.span(card.note, class_="text-body")
        done = [h.span("Added to your network", class_="lionet-done text-strong"), note]
        acts = [match_line(card.match, anchored) if card.match else None, match_facts(card.match) if card.match else None,
                undo_form(card.undo_event, done, "lionet-card__acts", anchored) if card.undo_event
                else h.div(done, class_="lionet-card__acts")]
    return person_card(view, search_id, acts, card_id, card.reason, card.fit, shown, anchored, card.aside_line,
                       card.old_year)


def network_href(flt: NetworkFilter, limit: int = NETWORK_STEP, view: str = "list", path: str = "/people") -> str:
    """The URL of the network list with the filter, a limit other than the first step and the map view."""
    query = {"q": flt.text.strip(), "import": flt.import_id, "new": "1" if flt.new_only else None,
             "limit": str(limit) if limit != NETWORK_STEP else None, "view": "map" if view == "map" else None}
    text = urlencode({k: v for k, v in query.items() if v})
    return f"{path}?{text}" if text else path


def is_filtered(flt: NetworkFilter) -> bool:
    return bool(flt.text.strip() or flt.import_id or flt.new_only)


def network_row(view: PersonView, n: int, back: str) -> Safe:
    """The person's network row: name as a link, role and place, Belgian organizations, new facts and the day added.

    n is the row's place in the list, which the Show more link jumps to; back is the list's URL.
    """
    day, month, year = view.added.split() if view.added else ("", "", "")
    return h.div(
        h.div(
            h.h3(h.a(view.name, href=with_back(f"/people/{view.person_id}?from=row", f"{back}#person-{n}")),
                 class_="lionet-row__name text-name"),
            h.p(role_line(view), class_="lionet-row__role text-body") if role_line(view) else None,
            h.p(orgs_line(view.orgs, view.more_orgs), class_="lionet-row__ties text-body") if view.orgs else None,
        ),
        h.div(
            h.span(plural(view.new_facts, "new fact", "new facts"), class_="lionet-new text-meta-strong") if view.new_facts else None,
            h.span(f"Added {day} {month[:3]} {year}", class_="lionet-row__meta text-meta") if view.added else None,
            class_="lionet-row__side",
        ),
        class_="lionet-row", id=f"person-{n}", data_person=view.person_id, data_place=view.lat is not None and view.lon is not None,
    )


def joined(items: list[object], sep: str = " · ") -> list[object]:
    return [part for n, item in enumerate(items) for part in ([sep] if n else []) + [item]]


def count_links(flt: NetworkFilter, total: int, new_facts: int) -> list[Safe]:
    """The count line's links: the people with new facts, which turns New facts only on, and the export."""
    links = []
    if new_facts and not flt.new_only:
        links.append(h.a(f"{new_facts:,} with new facts", href=network_href(flt.model_copy(update={"new_only": True}))))
    if total:
        links.append(h.a(f"Export these {total:,}" if is_filtered(flt) else "Export",
                         href=network_href(flt, path="/people/export.csv")))
    return links


def filter_bar(flt: NetworkFilter, total: int, not_on_map: int, action: str, import_name: str | None,
               new_facts: int = 0) -> list[Safe]:
    """The filter form with its tokens, then the count line over the whole filtered set with Clear all when filtered.

    import_name is the file name of the import the filter keeps; new_facts counts the people with a new fact.
    """
    tokens = [(f"From import {import_name}", flt.model_copy(update={"import_id": None}))] if flt.import_id else []
    tokens += [("New facts only", flt.model_copy(update={"new_only": False}))] if flt.new_only else []
    return [
        h.form(
            h.div(
                h.input(class_="lionet-input text-body", type="search", name="q", value=flt.text or None,
                        placeholder="Name, place or organization", aria_label="Filter your network"),
                h.button("Filter", class_="lionet-btn lionet-btn--quiet text-control"),
                class_="lionet-filter__box",
            ),
            h.input(type="hidden", name="import", value=flt.import_id) if flt.import_id else None,
            h.input(type="hidden", name="new", value="1") if flt.new_only else None,
            h.ul([h.li(h.span(text), h.a("Clear", href=network_href(rest), aria_label=f"Clear {text}"),
                       class_="lionet-token text-meta") for text, rest in tokens],
                 class_="lionet-tokens", aria_label="Active filters") if tokens else None,
            class_="lionet-filter", method="get", action=action, role="search",
        ),
        count_line(total, not_on_map, count_links(flt, total, new_facts),
                   h.a("Clear all", href="/people") if is_filtered(flt) else None),
    ]


def count_line(total: int, not_on_map: int, links: list[Safe], clear: Safe | None = None) -> Safe:
    """'214 people · 12 not on the map' then the links, and clear at the right."""
    count = [plural(total, "person", "people")] + ([f"{not_on_map:,} not on the map"] if not_on_map else [])
    return h.p(h.span(joined([" · ".join(count), *links])), clear, class_="lionet-count text-meta")


def show_more(shown: int, total: int, href: str, step: int = NETWORK_STEP, anchor: str | None = None) -> Safe | None:
    """'200 of 214 shown' and 'Show 14 more', linking to href at the first new item; None when everyone is shown.

    anchor is that item's id, person-<n> when not given.
    """
    if shown >= total:
        return None
    more = min(step, total - shown)
    return h.div(h.span(f"{shown:,} of {total:,} shown"),
                 h.a(f"Show {more:,} more", class_="lionet-btn lionet-btn--quiet text-control",
                     href=f"{href}#{anchor or f'person-{shown + 1}'}"),
                 class_="lionet-more text-meta")


def skipped_line(count: int, shown: bool, href: str) -> Safe | None:
    """'3 skipped people hidden' with Show, or '3 skipped people shown' with Hide; None when nobody was skipped."""
    if not count:
        return None
    words = plural(count, "skipped person", "skipped people") + (" shown" if shown else " hidden")
    return h.p(h.span(words), h.a("Hide" if shown else "Show", class_="lionet-link", href=href), class_="lionet-hidden text-meta")


def empty_network(home: bool) -> Safe:
    """The notice for a network with nobody in it; on Home it points up at the search box, elsewhere it links there."""
    how = "search above" if home else h.a("run a search", href="/")
    return h.div(h.h2("Your network is empty", class_="lionet-notice__title text-title"),
                 h.p("Import a CSV file of people you already know, or ", how, " and add people from the results.",
                     class_="text-body"),
                 h.div(h.a("Import", class_="lionet-btn lionet-btn--quiet text-control", href="/imports/new"),
                       class_="lionet-notice__acts"), class_="lionet-notice")


def nobody_matches(flt: NetworkFilter, import_name: str | None, everyone: int) -> Safe:
    """The notice for a filter that matches nobody, naming the text and the import; everyone is the network's size."""
    text, all_people = flt.text.strip(), plural(everyone, "person", "people")
    if text and flt.import_id:
        why = (f"Nobody from import {import_name} has “{text}” in their name, place or organization. Check the "
               f"spelling, clear the import filter, or use Clear all to see all {all_people}.")
    elif text:
        why = (f"Nobody in your network has “{text}” in their name, place or organization. Check the spelling, "
               f"or use Clear all to see all {all_people}.")
    else:
        why = None
    return h.div(h.h2("Nobody matches", class_="lionet-notice__title text-title"),
                 h.p(why, class_="text-body") if why else None, class_="lionet-notice")


FACT_STEP = 3
MATCH_NOTE = "These have the same name, but nothing in Lionet links them to this person for sure."


def role_line(view: PersonView) -> str:
    """Role and employer, then the place after ' · ', as the card, the network row and the profile say it."""
    job = ", ".join(x for x in (view.role, view.employer) if x)
    return " · ".join(x for x in (job, view.place) if x)


def post_form(action: str, label: str, button_class: str, here: str, **fields: str | list[str]) -> Safe:
    """A plain POST form with one button, the fields (one hidden input per value) and the page to go back to."""
    return h.form([h.input(type="hidden", name=k, value=v) for k, found in fields.items()
                   for v in ([found] if isinstance(found, str) else found)],
                  h.input(type="hidden", name="next", value=here),
                  h.button(label, type="submit", class_=button_class), method="post", action=action)


def undo_form(last: LastView, text: object, form_class: str, here: str, button_class: str = "lionet-link text-body") -> Safe:
    """The text of what a decision did, then its Undo, as one POST form with form_class."""
    return h.form(text, " ", h.input(type="hidden", name="next", value=here),
                  h.button("Undo", type="submit", class_=button_class),
                  method="post", action=f"/events/{last.event_id}/undo", class_=form_class)


def profile_banner(view: ProfileView, refused: bool, here: str) -> Safe | None:
    """The Banner of a refused undo, else the one after Remove with its Undo, else None."""
    if refused:
        return h.p(h.span(f"This could not be undone, because {view.person.name} changed since."),
                   class_="lionet-banner lionet-banner--failed text-body", role="status")
    if view.last and view.last.kind == "remove":
        return h.form(h.span(view.last.words), h.input(type="hidden", name="next", value=here),
                      h.button("Undo", type="submit", class_="lionet-link text-body"),
                      method="post", action=f"/events/{view.last.event_id}/undo", class_="lionet-banner text-body",
                      role="status")
    return None


def profile_state(view: ProfileView, here: str, route: str | None = None) -> Safe | list[Safe]:
    """The head's network state: since when with Remove from network, the done line of Add or Skip, else the buttons.

    With a route (a card's /searches/<id>/people/<key>) the buttons decide for every record on the card.
    """
    person, last, pid = view.person, view.last, view.person.person_id
    if last and last.kind in ("add", "skip"):
        done = h.span(last.words, class_="lionet-done text-strong" if last.kind == "add" else "text-strong")
        return undo_form(last, done, "lionet-profile__acts", here)
    if person.status == "in_list":
        since = f"In your network since {person.added}" if person.added else "In your network"
        return h.form(h.span(since), h.input(type="hidden", name="next", value=here),
                      h.button("Remove from network", type="submit", class_="lionet-link text-meta"),
                      method="post", action=f"/people/{pid}/remove", class_="lionet-profile__status text-meta")
    quiet = "lionet-btn lionet-btn--quiet text-control"
    skip = post_form(f"{route or f'/people/{pid}'}/skip", "Skip", quiet, here)
    if match := view.name_match:
        theirs, query = f"/people/{match.person_id}", here.partition("?")[2]
        line = h.p("Same name as ", h.a(match.name, href=with_back(theirs, here)), " in your network",
                   class_="lionet-card__match text-body")
        if route:
            same = post_form(f"{route}/same", "Same person", quiet, here, match=match.person_id)
            new = post_form(f"{route}/new", "Add as new", quiet, here, match=match.person_id)
        else:
            same = post_form(f"{theirs}/merge", "Same person", quiet, f"{theirs}?{query}" if query else theirs, other=pid)
            new = post_form(f"/people/{pid}/add", "Add as new", quiet, here, not_same=match.person_id)
        table = h.div(h.div(h.div(compare_table(view.name_compare, here), class_="lionet-line__main"), class_="lionet-line"),
                      class_="lionet-lines") if view.name_compare else None
        return [line, table, h.div(same, new, skip, class_="lionet-profile__acts")]
    return h.div(post_form(f"{route or f'/people/{pid}'}/add", "Add", "lionet-btn lionet-btn--add text-control", here), skip,
                 class_="lionet-profile__acts")


def back_line(back: BackLink | None, place: ListPlace | None) -> list[Safe]:
    """The BackLink part: the back link, and under it the walk line when the page was opened from a search."""
    if back is None:
        return []
    lines = [h.p(h.a(back.label, href=back.href), class_="lionet-back text-meta")]
    if place:
        steps = [h.a("Previous", href=place.previous, rel="prev") if place.previous else None,
                 h.a("Next", href=place.next, rel="next") if place.next else None]
        lines.append(h.p(joined([h.span(f"{place.position:,} of {place.total:,}"), *filter(None, steps)]),
                         class_="lionet-walk text-meta"))
    return lines


def profile_head(view: ProfileView, back: BackLink | None, place: ListPlace | None, here: str,
                 route: str | None = None) -> list[Safe]:
    """The back link and walk line, then the name, the role line, the combined line and the network state."""
    return [*back_line(back, place),
            h.div(h.h1(view.person.name, class_="lionet-profile__name text-name"),
                  h.p(role_line(view.person), class_="lionet-profile__role text-body") if role_line(view.person) else None,
                  h.p(h.a(f"Combined from {view.records} records", href="#sources"), class_="lionet-profile__combined text-small")
                  if view.records > 1 else None,
                  profile_state(view, here, route),
                  class_="lionet-profile__head")]


def contact_value(contact: ContactView, here: str) -> list[Safe]:
    """An email or phone value as Lionet found it: the source name that opens its proof, or an import's cite line."""
    claim = contact.claim
    scheme = "mailto" if contact.kind == "email" else "tel"
    link = h.a(contact.value, href=f"{scheme}:{contact.value}")
    if contact.found:
        return [h.div(link, " ", proof(claim.model_copy(update={"quote": None}),
                                       f"Source for the {NOUN[contact.kind]}: {claim.source}", f"{here}#contact"),
                      class_="lionet-contact__value text-body")]
    cite = [h.a(claim.label, href=with_back(claim.href, here)), f", {claim.date}"]
    return [h.p(link, class_="lionet-contact__value text-body"), h.p(cite, class_="lionet-cite text-small")]


def linkedin_value(contact: ContactView, here: str) -> list[Safe]:
    """The LinkedIn address, and under it the record or import it came from, when there is one."""
    when = f", {contact.date}" if contact.date else None
    cite = h.p(h.a(contact.label, href=with_back(contact.href, here)), when, class_="lionet-cite text-small") if contact.label else None
    return [h.p(h.a(contact.value, href=contact.url), class_="lionet-contact__value text-body"), cite]


def contact_row(view: ProfileView, contact: ContactView, here: str) -> Safe:
    """One Contact row: the kind, the value with its source, and Not correct for an email or phone.

    A value just removed shows as one line with Undo, over the next value of that kind if Lionet holds one.
    """
    removed = None
    if contact.removed and view.last:
        removed = undo_form(view.last, [h.span(contact.removed), h.span("· Removed")], "lionet-skipline text-body", f"{here}#contact")
    if contact.kind == "linkedin":
        return h.div(h.dt(FIELDS[contact.kind], class_="text-label"), h.dd(linkedin_value(contact, here)), class_="lionet-contact__row")
    shown = contact_value(contact, here) if contact.claim else []
    acts = h.dd(post_form(f"/claims/{contact.claim.claim_id}/reject", "Not correct", "lionet-link text-meta", f"{here}#contact"),
                class_="lionet-contact__acts") if contact.claim else None
    return h.div(h.dt(FIELDS[contact.kind], class_="text-label"), h.dd(removed, shown), acts, class_="lionet-contact__row")


def contact_block(view: ProfileView, here: str) -> Safe | None:
    """Email, phone and LinkedIn, each with its value and where it came from; Email and Phone have Not correct.

    A network person with none shows a line that points to the Import page; anyone else with none gets no section.
    """
    rows = [contact_row(view, contact, here) for contact in view.contact]
    if not rows and view.person.status != "in_list":
        return None
    none = h.p("Lionet found no contact details. An ", h.a("import", href="/imports/new"), " can add them.",
               class_="lionet-note text-small")
    return h.section(h.h2("Contact", class_="lionet-section text-title"), h.dl(rows, class_="lionet-contact") if rows else none,
                     class_="lionet-profile__section", id="contact")


def lookup_line(view: LookupView, person_id: str, here: str) -> Safe:
    """The lookup container under the summary, in the state's markup; its button posts the lookup and returns here."""
    attrs = {"id": "lookup", "role": "status", "tabindex": "-1"}
    press = lambda label: post_form(f"/people/{person_id}/lookup", label, "lionet-btn lionet-btn--quiet text-control",
                                    f"{here}#lookup")
    if view.state == "running":
        return h.div(h.span("Looking up more…"), h.span(class_="lionet-status__bar"), class_="lionet-status text-strong", **attrs)
    if view.state == "stopped":
        return h.div(h.p(view.words, class_="text-strong"), press("Try again"), class_="lionet-status-note", **attrs)
    return h.div(h.span(view.words) if view.words else None, press("Look up again" if view.words else "Look up more"),
                 class_="lionet-more text-meta", **attrs)


def summary_list(rows: list[SummaryRow]) -> Safe | None:
    """The SummaryList under the head: each row's key and value with its years; contact values link, none reads 'Not found'."""
    def value(row: SummaryRow) -> Safe:
        if row.key == "Contact":
            if not row.claim_ids:
                return h.dd(row.value, class_="lionet-contact__none text-body")
            return h.dd(joined([h.a(x, href=f"{'mailto' if '@' in x else 'tel'}:{x}") for x in row.value.split(" · ")]),
                        class_="text-body")
        return h.dd(row.value, [", ", h.span(row.years, class_="text-year")] if row.years else None, class_="text-body")

    return h.dl([h.div(h.dt(row.key, class_="text-label"), value(row), class_="lionet-summary-list__row") for row in rows],
                class_="lionet-summary-list") if rows else None


def cite_line(view: ClaimView, back: str) -> Safe:
    """The page title or record label as a link to the source page, the date when known, and Original page."""
    when = f", {view.date}" if view.date != UNKNOWN_DATE else None
    original = [" · ", h.a("Original page", href=view.url)] if view.url else None
    return h.p(h.a(view.label, href=with_back(view.href, back)), when, original, class_="lionet-cite text-small")


def proof(view: ClaimView, label: str, back: str) -> Safe:
    """The source name that opens the fact's proof: its quote, years and cite line; label is the accessible name."""
    return h.details(
        h.summary(view.source, class_="lionet-proof__name text-small", aria_label=label),
        h.div(h.blockquote(view.quote.text, class_="lionet-quote text-quote") if view.quote else None,
              h.p(f"Years: {view.all_years}", class_="lionet-cite text-small") if view.all_years else None,
              cite_line(view, back), class_="lionet-proof__body"),
        class_="lionet-proof")


def claim_line(view: ClaimView, last: LastView | None, here: str) -> Safe:
    """A fact as the Claim part: New, the fact and its years, the source name that opens its proof, and Not correct.

    The fact the latest decision removed shrinks to one line with Undo.
    """
    anchor = f"claim-{view.claim_id}"
    years = [", ", h.span(view.years, class_="text-year")] if view.years else None
    if last and last.kind == "reject_claim" and last.claim_id == view.claim_id:
        return h.div(undo_form(last, [h.span(view.what, years), h.span("· Removed")], "lionet-skipline text-body",
                               f"{here}#{anchor}"), class_="lionet-claim lionet-claim--removed", id=anchor)
    new = h.span("New", class_="lionet-new text-label") if view.is_new else None
    back = f"{here}#{anchor}"
    head = h.div(h.div(h.span(new, view.what, years, class_="lionet-claim__what text-body"), " ",
                       proof(view, f"Source for {view.what}: {view.source}", back),
                       class_="lionet-claim__line"),
                 post_form(f"/claims/{view.claim_id}/reject", "Not correct", "lionet-link text-meta", back,
                           also=view.fold_ids),
                 class_="lionet-claim__head")
    return h.div(head, class_="lionet-claim", id=anchor)


def fold_line(fold: FoldView) -> Safe:
    """The last Work line, Also named at n other organizations: a proof that lists them, and no Not correct."""
    what = f"Also named at {plural(fold.count, 'other organization', 'other organizations')}"
    listed = " · ".join(fold.orgs[:FOLD_SHOWN]) + (" · …" if len(fold.orgs) > FOLD_SHOWN else "")
    proof = h.details(
        h.summary(fold.source, class_="lionet-proof__name text-small", aria_label=f"Source for {what}: {fold.source}"),
        h.div(h.p(listed, class_="lionet-cite text-small"), class_="lionet-proof__body"), class_="lionet-proof")
    return h.div(h.div(h.div(h.span(what, class_="lionet-claim__what text-body"), " ", proof, class_="lionet-claim__line"),
                       class_="lionet-claim__head"), class_="lionet-claim", id="work-fold")


def title_head(view: ClaimView, here: str) -> Safe:
    """One loose title inside the gathered line: New, the wording and years, its quote and cite, and Not correct."""
    anchor = f"claim-{view.claim_id}"
    new = h.span("New", class_="lionet-new text-label") if view.is_new else None
    years = [", ", h.span(view.years, class_="text-year")] if view.years else None
    return h.div(h.div(h.p(new, view.what, years, class_="lionet-claim__what text-body"),
                       h.blockquote(view.quote.text, class_="lionet-quote text-quote") if view.quote else None,
                       cite_line(view, f"{here}#{anchor}"), class_="lionet-claim__line"),
                 post_form(f"/claims/{view.claim_id}/reject", "Not correct", "lionet-link text-meta", f"{here}#{anchor}",
                           also=view.fold_ids),
                 class_="lionet-claim__head", id=anchor)


def titles_line(titles: TitlesView, here: str) -> Safe:
    """The gathered loose titles: one sentence and a proof that lists each title with its quote, cite and Not correct."""
    proof = h.details(
        h.summary(titles.source, class_="lionet-proof__name text-small", aria_label=f"Source for {titles.what}: {titles.source}"),
        h.div([title_head(v, here) for v in titles.facts], class_="lionet-proof__body"), class_="lionet-proof")
    return h.div(h.div(h.div(h.span(titles.what, class_="lionet-claim__what text-body"), " ", proof, class_="lionet-claim__line"),
                       class_="lionet-claim__head"), class_="lionet-claim", id="work-titles")


def with_all(here: str, anchor: str) -> str:
    """The page's path and query with all=<anchor> set in place of any all."""
    path, _, query = here.partition("?")
    return f"{path}?{urlencode([*(q for q in parse_qsl(query) if q[0] != 'all'), ('all', anchor)])}"


def head_place(group: FactGroup, view: ProfileView) -> bool:
    """Whether the group's only line is the place the head shows."""
    place = view.person.place
    return bool(place and len(group.facts) == 1 and fold(group.facts[0].what) == fold(f"Based in {place}"))


def fact_groups(view: ProfileView, here: str, every: str | None) -> list[Safe]:
    """Each fact section under its heading, its first three facts unless every is 1 or the section's id, then Show n more.

    A section is left out when all its lines stand in the summary, and Places when its only line is the head's place.
    """
    covered = {i for row in view.summary for i in row.claim_ids}
    out = []
    for group in view.facts:
        anchor = group.title.split()[0].lower()
        if (all(c.claim_id in covered for c in group.facts) and not group.fold and not group.titles) or (
                group.title == "Places" and head_place(group, view)):
            continue
        items = ([claim_line(c, view.last, here) for c in group.facts] + ([titles_line(group.titles, here)] if group.titles else [])
                 + ([fold_line(group.fold)] if group.fold else []))
        shown = items if every in ("1", anchor) else items[:FACT_STEP]
        more = len(items) - len(shown)
        out.append(h.section(
            h.h2(group.title, class_="lionet-section text-title"), h.div(shown),
            h.p(h.a(f"Show {more:,} more", class_="lionet-link", href=f"{with_all(here, anchor)}#{anchor}"),
                class_="lionet-more text-meta") if more else None,
            class_="lionet-profile__section", id=anchor))
    return out


def done_line(last: LastView, here: str) -> Safe:
    """A done line whose Undo returns to here, anchor included."""
    return h.div(h.div(undo_form(last, last.words, "text-body", here), class_="lionet-line__main"), class_="lionet-line lionet-line--done")


def found_as_block(view: ProfileView, here: str) -> Safe | None:
    """Sources: each record's source with its fact count and Not this person where the record can be separated."""
    pid, last = view.person.person_id, view.last
    rows = [h.div(
        h.div(h.p(h.a(r.label, href=with_back(r.href, here)), " ",
                  h.span(f"· {plural(r.facts, 'fact', 'facts') if r.facts else 'no facts'}", class_="lionet-line__meta text-meta"),
                  class_="text-body"),
              class_="lionet-line__main"),
        post_form(f"/people/{pid}/not-same", "Not this person", "lionet-link text-meta", f"{here}#sources", other=r.record_id)
        if r.separate else None,
        class_="lionet-line") for r in view.found_as]
    if last and last.separated:
        rows.append(done_line(last, f"{here}#sources"))
    return h.section(h.h2("Sources", class_="lionet-section text-title"), h.div(rows, class_="lionet-lines"),
                     class_="lionet-profile__section", id="sources") if rows else None


def possible_line(compare: CompareView, match: PersonView, person_id: str, here: str) -> Safe:
    """A same-name person as a Compare table with Same person and Different person."""
    quiet, here = "lionet-btn lionet-btn--quiet text-control", f"{here}#matches"
    return h.div(
        h.div(compare_table(compare, here), class_="lionet-line__main"),
        h.div(post_form(f"/people/{person_id}/merge", "Same person", quiet, here, other=match.person_id),
              post_form(f"/people/{person_id}/not-same", "Different person", quiet, here, other=match.person_id),
              class_="lionet-line__acts"),
        class_="lionet-line lionet-line--compare",
    )


def possible_block(view: ProfileView, here: str) -> Safe | None:
    """Possible matches under their note, and the done line of the latest merge or different-person decision."""
    last = view.last
    rows = [possible_line(c, m, view.person.person_id, here) for c, m in zip(view.compares, view.possible)]
    if last and (last.kind == "merge" or (last.kind == "not_same" and not last.separated)):
        rows.append(done_line(last, f"{here}#matches"))
    if not rows:
        return None
    return h.section(h.h2("Possible matches", class_="lionet-section text-title"),
                     h.p(MATCH_NOTE, class_="lionet-note text-small"), h.div(rows, class_="lionet-lines"),
                     class_="lionet-profile__section", id="matches")


def banner(text: str, link: tuple[str, str] | None = None) -> Safe:
    """One line on what an action changed elsewhere, with the next step as a link; link is (label, href)."""
    return h.p(h.span(text), h.a(link[0], href=link[1]) if link else None, class_="lionet-banner text-body", role="status")


IMPORT_NOTES = {
    "name": "The person's full name.",
    "email": "A contact detail. Lionet also recognizes the person by it in a later import.",
    "phone": "A contact detail.",
    "organization": "Where the person works.",
    "role": "The person's job title.",
    "city": "With state and country, puts the person on the map.",
    "state": "The US state, or the province or region elsewhere.",
    "country": "The country of the city.",
    "linkedin_url": "The address of their LinkedIn profile. Lionet recognizes the person by it in later imports and searches.",
    "orcid": "Their ORCID iD. Lionet recognizes the person by it in later imports and searches.",
    "profile": "The address of the person's page in Lionet, as a Lionet export writes it. Lionet recognizes the person by it.",
}
OUTCOME_WORDS = {"new": "New", "update": "In your network", "name_match": "Same name"}
IMPORT_ROWS_SHOWN = 200


def data_table(label: str, headers: list[str], rows: list[list[tuple[str, str | None]]]) -> Safe:
    """A DataTable in its scrolling region; each cell is its text and an extra class, such as lionet-table__failed."""
    return h.div(
        h.table(h.thead(h.tr([h.th(c, scope="col", class_="text-label") for c in headers])),
                h.tbody([h.tr([h.td(text, class_=" ".join(filter(None, ["text-meta", extra]))) for text, extra in row])
                         for row in rows]),
                class_="lionet-table"),
        class_="lionet-table-wrap", role="region", aria_label=label, tabindex="0",
    )


def upload_form(error: str | None) -> Safe:
    """The CSV file Field with its hint and Upload; error is the sentence under the field."""
    return h.form(
        h.div(
            h.label("CSV file", class_="lionet-field__label text-strong", for_="file"),
            h.p("The first row holds the column names. Commas and semicolons both work.", class_="lionet-field__hint text-small",
                id="file-hint"),
            h.input(class_="lionet-input text-body", id="file", name="file", type="file", accept=".csv,text/csv",
                    aria_describedby="file-hint file-error" if error else "file-hint",
                    aria_invalid="true" if error else None, autofocus=bool(error)),
            h.p(error, class_="lionet-error text-small", id="file-error") if error else None,
            class_="lionet-field",
        ),
        h.button("Upload", class_="lionet-btn lionet-btn--dark text-control"),
        method="post", action="/imports", enctype="multipart/form-data",
    )


def import_columns(columns: tuple[str, ...]) -> list[Safe]:
    """The heading, note and table of the columns Lionet reads."""
    return [
        h.h2("Columns Lionet reads", class_="lionet-section text-label"),
        h.p("Name your columns like this, in any order. Lionet ignores other columns, and a blank cell changes nothing for "
            "someone already in your network.", class_="lionet-note text-small"),
        data_table("Columns Lionet reads", ["Column", "Required", "What Lionet does with it"],
                   [[(c, None), ("Yes" if c == "name" else "No", None), (IMPORT_NOTES[c], "lionet-table__text")]
                    for c in columns]),
    ]


def importable(preview: ImportPreview) -> int:
    return sum(preview.counts.get(k, 0) for k in OUTCOME_WORDS)


def import_counts(preview: ImportPreview) -> Safe:
    """The counts in words, a count of 0 left out."""
    counts = preview.counts
    lines = [plural(counts.get("new", 0), "new person", "new people"),
             f"{counts.get('update', 0):,} already in your network",
             f"{counts.get('name_match', 0):,} with the same name as someone in your network",
             plural(counts.get("skipped", 0), "row skipped", "rows skipped")]
    shown = [line for line, n in zip(lines, [counts.get(k, 0) for k in ("new", "update", "name_match", "skipped")]) if n]
    return h.ul([h.li(line) for line in shown], class_="lionet-summary__counts text-body")


def import_notes(preview: ImportPreview) -> list[Safe]:
    """What Lionet does with rows already in the network, why rows are skipped, the ignored columns and row notes."""
    notes = []
    if updates := preview.counts.get("update", 0):
        notes.append(f"Lionet adds what is new in the {plural(updates, 'row', 'rows')} already in your network to their "
                     "profiles.")
    notes += [r.message for r in preview.rows if r.outcome == "skipped" and r.message]
    if ignored := preview.ignored_columns:
        notes.append(f"Lionet ignores {plural(len(ignored), 'column', 'columns')}: {', '.join(ignored)}.")
    lines = [h.p(" ".join(notes), class_="lionet-note text-small")] if notes else []
    return lines + [h.p(r.message if r.message.startswith("Row ") else f"Row {r.n}. {r.message}", class_="lionet-note text-small")
                    for r in preview.rows if r.outcome != "skipped" and r.message]


def facts_line(*parts: str | None) -> str:
    return " · ".join(p for p in parts if p)


def compare_cell(values: list[CompareValue], more: int, back: str | None, none: str | None = None) -> Safe:
    """One side of a Compare row: its value, a list for several, or the words of an empty side."""
    if not values:
        return h.td(none, class_="lionet-compare__none")
    items = [h.a(v.text, href=with_back(v.href, back)) if v.href else v.text for v in values]
    if len(items) == 1 and not more:
        return h.td(items)
    return h.td(h.ul([h.li(item) for item in items], [h.li(f"and {more:,} more")] if more else None,
                     class_="lionet-compare__list"))


def compare_row(row: CompareRow, view: CompareView, back: str | None) -> Safe:
    mark = [" ", h.span("Differs", class_="lionet-compare__differs text-label")] if row.differs else None
    return h.tr(h.th(row.field, mark, scope="row"),
                compare_cell(row.left, row.left_more, None, view.left_none),
                compare_cell(row.right, row.right_more, back if row.field == "Name" else None, "Not known"))


def compare_table(view: CompareView, back: str | None = None) -> Safe:
    """The Compare part: the two records side by side; back is the page the other person's name link returns to."""
    return h.table(
        h.caption(view.caption),
        h.thead(h.tr(h.td(), [h.th(t, scope="col", class_="text-label") for t in view.titles])),
        h.tbody([compare_row(r, view, back) for r in view.rows]),
        class_="lionet-compare",
    )


def name_match(row: ImportRow, view: PersonView, compare: CompareView) -> Safe:
    """One name match: the unticked box 'Row 7. Same as <name>?' and the file's row beside the network person's."""
    return h.div(h.div(
        h.p(h.input(type="checkbox", id=f"m{row.n}", name="merge", value=str(row.n)),
            h.label(f"Row {row.n}. Same as ", h.a(view.name, href=f"/people/{view.person_id}"), "?", class_="text-body",
                    for_=f"m{row.n}"), class_="lionet-check"),
        compare_table(compare),
        class_="lionet-line__main"), class_="lionet-line")


def name_matches(rows: list[ImportRow], views: dict[str, PersonView], compares: dict[int, CompareView]) -> list[Safe]:
    """The name matches under their heading, with the header box that ticks them all."""
    shown = [name_match(r, views[r.person_id], compares[r.n]) for r in rows
             if r.outcome == "name_match" and r.person_id in views]
    if not shown:
        return []
    return [
        h.h2("Same name as someone in your network", class_="lionet-section text-label"),
        h.p("Tick a row only if it is the same person. An unticked row becomes a new person, and you can still merge it "
            "later from the profile.", class_="lionet-note text-small"),
        h.div(h.p(h.input(type="checkbox", id="all", name="same_all", value="1"),
                  h.label("All of these are the same person", class_="text-strong", for_="all"), class_="lionet-check"),
              class_="lionet-summary__all"),
        h.div(shown, class_="lionet-lines"),
    ]


def what_happens(row: ImportRow) -> tuple[str, str | None]:
    if row.outcome != "skipped":
        return OUTCOME_WORDS[row.outcome], None
    return ("Skipped" if name_key(row.name) else "Skipped: no name"), "lionet-table__failed"


def import_rows(preview: ImportPreview, columns: tuple[str, ...]) -> list[Safe]:
    """The heading and table of the file's rows with what happens to each, the first 200 and how many there are."""
    label, rows = f"Rows in {preview.filename}", preview.rows
    return [
        h.h2(label, " ", h.span(f"{len(rows):,}"), class_="lionet-section text-label"),
        data_table(label, ["Row", "What happens", *columns],
                   [[(str(r.n), None), what_happens(r), *[(r.cells.get(c, ""), None) for c in columns]]
                    for r in rows[:IMPORT_ROWS_SHOWN]]),
        h.div(h.span(f"{IMPORT_ROWS_SHOWN:,} of {len(rows):,} shown"), class_="lionet-more text-meta")
        if len(rows) > IMPORT_ROWS_SHOWN else None,
    ]
