"""Every value that crosses a module boundary in Lionet."""
import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    ValidationInfo,
    field_validator,
    model_validator,
)

CONTRACTS_VERSION = "2"
NORMALIZE_VERSION = 1

ListStatus = Literal["candidate", "in_list", "skipped"]
Section = Literal["network", "new"]
ClaimKind = Literal["topic", "affiliation", "role", "location", "availability", "email", "phone", "death"]
Relation = Literal[
    "studied_at", "works_at", "worked_at", "affiliated_with", "hosted_by",
    "fellow_of", "member_of", "consul_for", "born_in", "lives_in", "origin",
]
DateMethod = Literal[
    "page_date", "sitemap", "wayback_first_seen", "document_heading",
    "record_field", "read_date", "sheet_date", "stated_in_quote",
]
DatePrecision = Literal["year", "month", "day"]
SourceKind = Literal["page", "record", "seed_page", "import", "vendor_record", "vendor_page"]
StepStatus = Literal["running", "ok", "error", "skipped", "interrupted"]
SearchStatus = Literal["queued", "running", "done", "failed", "interrupted"]
SearchKind = Literal["search", "job"]
LaneName = Literal["seeds", "openalex", "web", "web_topic", "scout", "linkedin"]
ChipOrigin = Literal["parsed", "edited"]
Depth = Literal["quick"]
IdentifierScheme = Literal["seed", "openalex", "orcid", "profile_url", "mention", "email", "import"]
Ask = Literal["talk", "mentor", "host", "join", "other"]
PlaceKind = Literal["metro", "anywhere_us", "abroad"]
Need = Literal["must", "nice"]
CallKind = Literal["http", "llm"]
LLMMode = Literal["live", "record", "replay", "prefer"]
CacheMode = Literal["refresh", "prefer", "only", "none"]
GoldTie = Literal["flemish", "belgian", "none", "unverified"]
PickVerdict = Literal["found", "event page", "missed", "no lane in slice"]
GoldGroup = Literal["dev", "held-out", "other"]
EventKind = Literal["add", "skip", "merge", "not_same", "reject_claim", "remove", "import", "export", "undo"]
CutReason = Literal["no_belgian_evidence", "weak_openalex", "no_claim", "outside_country", "no_tie", "over_cap", "died"]
Aside = Literal["outside", "abroad", "unfit"]
TieGrade = Literal["strong", "medium", "weak", "none"]
RoleFit = Literal["met", "fails", "unknown"]
JobFit = Literal["known", "employer", "none"]
FitVerdict = Literal["yes", "partly", "no"]
PlaceFit = Literal["inside", "outside", "abroad", "unknown", "none"]
AddedVia = Literal["search", "import", "profile"]
CardState = Literal["network", "new", "name_match", "added", "skipped"]
LookupKind = Literal["openalex_author", "orcid_employment", "web_person"]
Verdict = Literal["matched", "ambiguous", "no_match", "error"]
LookupOutcome = Literal["added", "nothing_new", "not_sure", "failed"]
# Ids the alias file holds and lionet-orgs fetches; org rows from the OpenAlex lane may also use openalex: ids.
REGISTRY_ID = re.compile(r"ror:0[a-z0-9]{6}[0-9]{2}|wikidata:Q[0-9]+")
ORG_ID = re.compile(rf"{REGISTRY_ID.pattern}|openalex:I[0-9]+")


def normalize(text: str) -> str:
    """NFC, NBSP to space, straight quotes, single spaces, newlines kept; bump NORMALIZE_VERSION on any change."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace(" ", " ").replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"').replace("„", '"').replace("‚", "'")
    return "\n".join(line.strip() for line in re.sub(r"[^\S\n]+", " ", text).split("\n")).strip()


def name_key(name: str) -> str:
    """Fold a name for grouping: accents and case dropped, letters and digits only, single spaces."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", bare.casefold()))


TITLES = re.compile(r"^(?:(?:prof|dr|ir|mr|ms)(?:\.\s*|\s+))+", re.IGNORECASE)
# PhD in any case, but MBA and MD only in one case, so surnames such as Mba stay.
CREDENTIALS = re.compile(r"(?:[\s,]+(?:(?i:PhD|Ph\.D)|MBA|mba|MD|md)\.?)+$")


def clean_name(name: str) -> str:
    """The name on one line, without leading titles (Prof., Dr., Mr., Ms.) and trailing credentials (PhD, MBA, MD)."""
    return CREDENTIALS.sub("", TITLES.sub("", " ".join(normalize(name).split()))).strip(" ,")


class HttpClient(Protocol):
    def get(self, url: str, params: dict[str, str] | None = None, *, redirects: int = 0,
            agent: str | None = None, check: Callable[[str], None] | None = None,
            cache: CacheMode = "refresh") -> httpx.Response: ...

    def post(self, url: str, body: dict, params: dict[str, str] | None = None, *, timeout_s: float | None = None,
             cost: Callable[[bytes], float | None] | None = None, keep: Callable[[bytes], bool] | None = None,
             cache: CacheMode = "refresh", before: Callable[[], None] | None = None) -> httpx.Response: ...


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Span(Model):
    start: int
    end: int


class Chip(Model):
    text: str
    span: Span | None = None
    origin: ChipOrigin
    ref: str | None = None
    need: Need = "must"
    related: list[str] = []
    research: bool | None = None


class Place(Model):
    text: str
    span: Span | None = None
    origin: ChipOrigin
    kind: PlaceKind | None = None
    need: Need = "nice"


class WebQuery(Model):
    text: str
    lang: Literal["en", "nl"]


class Chips(Model):
    topics: list[Chip] = []
    institutions: list[Chip] = []
    place: Place | None = None
    ask: Ask | None = None
    roles: list[Chip] = []
    tie: Chip | None = None
    version: int = 1
    queries: list[WebQuery] = []


class Search(Model):
    id: str
    kind: SearchKind = "search"
    question: str
    depth: Depth = "quick"
    chips: Chips | None = None
    chips_origin: ChipOrigin | None = None
    status: SearchStatus
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
    rerun_of: str | None = None
    code_sha: str | None
    dirty: bool
    llm_mode: LLMMode
    settings_json: str
    boot_id: str
    user_id: None = None


class Source(Model):
    id: str
    kind: SourceKind
    url: str
    title: str | None = None
    text: str
    raw_json: str | None = None
    content_hash: str
    normalize_version: int = NORMALIZE_VERSION
    source_date: str | None = None
    date_method: DateMethod | None = None
    fetched_at: datetime | None = None

    @field_validator("url")
    @classmethod
    def _http_only(cls, url: str, info: ValidationInfo) -> str:
        """An http or https URL; an fn: URL only for the import kind, which Lionet writes itself."""
        if url.startswith("fn:") and info.data.get("kind") == "import":
            return url
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"source url must be http or https: {url!r}")
        return url


def record_source(url: str, title: str, fields: list[tuple[str, object]], raw: dict, fetched_at: datetime,
                  source_date: str | None = None, *,
                  kind: Literal["record", "vendor_record", "import"] = "record",
                  ) -> tuple[Source, dict[str, tuple[int, int]]]:
    """A record Source (vendor_record for a vendor's answer, import for a CSV row) with a `path: value` line per value.

    Returns it with each line's offsets by path. The id holds the kind and the content hash, so a record
    whose text changed is stored as a new source. An import row's date method is sheet_date.
    """
    lines, spans, at = [], {}, 0
    for path, value in fields:
        if value is None or value == "":
            continue
        line = normalize(f"{path}: {value}")
        spans[path] = (at, at + len(line))
        lines.append(line)
        at += len(line) + 1
    text = "\n".join(lines)
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    return Source(
        id=hashlib.sha1(f"{kind}\0{url}\0{content_hash}".encode()).hexdigest(), kind=kind, url=url, title=title,
        text=text, raw_json=json.dumps(raw, ensure_ascii=False, sort_keys=True), content_hash=content_hash,
        source_date=source_date, fetched_at=fetched_at,
        date_method=("sheet_date" if kind == "import" else "record_field") if source_date else None,
    ), spans


# One pass over vendor markdown: escapes, link and image text (one bracket level inside), then **, *, __, _ on a line.
MARKDOWN = re.compile(
    r"\\([!-/:-@\[-`{-~])"
    r"|!?\[((?:[^\[\]]|\[[^\]]*\])*)\]\((?:[^()]|\([^()]*\))*\)"
    r"|(\*\*|\*)(?=\S)(.+?)(?<=\S)\3(?!\*)"
    r"|(?<!\w)(__|_)(?=\S)(.+?)(?<=\S)\5(?!\w)"
)


def _plain(match: re.Match) -> str:
    escaped, anchor, _, starred, _, underscored = match.groups()
    if escaped is not None:
        return escaped
    return MARKDOWN.sub(_plain, next(g for g in (anchor, starred, underscored) if g is not None))


def page_source(url: str, title: str | None, markdown: str, raw: dict, fetched_at: datetime,
                source_date: str | None, *, kind: Literal["vendor_page", "page"] = "vendor_page",
                plain: bool = False, date_method: DateMethod | None = None) -> Source:
    """A Source of the given kind whose text is the vendor's markdown as plain text, so a quote matches what the reader sees.

    Links keep their anchor text; emphasis marks, heading markers and backslash escapes go. plain skips that pass
    and only normalizes. The id holds the kind and the content hash, so a page whose text changed is a new source.
    date_method says where source_date comes from; without it a given date counts as a field of the record.
    """
    text = normalize(markdown if plain else MARKDOWN.sub(_plain, re.sub(r"^#{1,6}[ \t]+", "", markdown, flags=re.MULTILINE)))
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    return Source(
        id=hashlib.sha1(f"{kind}\0{url}\0{content_hash}".encode()).hexdigest(), kind=kind, url=url,
        title=" ".join(title.split()) or None if title else None, text=text,
        raw_json=json.dumps(raw, ensure_ascii=False, sort_keys=True),
        content_hash=content_hash, source_date=source_date,
        date_method=(date_method or "record_field") if source_date else None, fetched_at=fetched_at,
    )


class OrgFacts(Model):
    id: str
    name: str
    country_code: str | None = None
    region: str | None = None
    name_lang: str | None = None
    city: str | None = None
    lat: float | None = None
    lon: float | None = None

    @field_validator("id")
    @classmethod
    def _id_form(cls, value: str) -> str:
        if not ORG_ID.fullmatch(value):
            raise ValueError(f"org id must be ror:<id>, wikidata:<Q> or openalex:<I>: {value!r}")
        return value


class Org(OrgFacts):
    source_id: str
    fetched_at: datetime


class Claim(Model):
    id: str
    person_id: str
    kind: ClaimKind
    relation: Relation | None = None
    org_id: str | None = None
    value: str
    quote: str
    quote_start: int
    quote_end: int
    source_id: str
    claim_date: str | None = None
    date_precision: DatePrecision | None = None
    date_method: DateMethod | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    # The calendar years the source lists for this claim, when it lists them.
    years: list[int] = []
    lat: float | None = None
    lon: float | None = None
    # When Lionet first stored the claim; empty on rows from before migration 006.
    first_seen_at: datetime | None = None
    rejected_at: datetime | None = None


class Person(Model):
    id: str
    display_name: str
    name_key: str
    list_status: ListStatus = "candidate"
    merged_into: str | None = None
    merged_at: datetime | None = None
    seen_at: datetime | None = None


class ClaimDraft(Model):
    person_id: str
    kind: ClaimKind
    relation: Relation | None = None
    org_id: str | None = None
    value: str
    quote: str
    quote_start: int
    quote_end: int
    source: Source
    claim_date: str | None = None
    date_precision: DatePrecision | None = None
    date_method: DateMethod | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    # The calendar years the source lists for this claim, when it lists them.
    years: list[int] = []
    lat: float | None = None
    lon: float | None = None

    @model_validator(mode="after")
    def _quote_at_offsets(self) -> "ClaimDraft":
        if not self.quote or not 0 <= self.quote_start < self.quote_end <= len(self.source.text):
            raise ValueError(f"empty quote or offsets [{self.quote_start}:{self.quote_end}] outside source {self.source.id}")
        found = self.source.text[self.quote_start:self.quote_end]
        if found != self.quote:
            raise ValueError(f"quote not at [{self.quote_start}:{self.quote_end}] of source {self.source.id}: {found!r}")
        return self


class Identifier(Model):
    scheme: IdentifierScheme
    value: str


# The extract task's answer: every person one part of a page names, with quotes the model copied from it.
class PageRelation(Model):
    relation: Relation
    org: str
    quote: str
    year_from: int | None = None
    year_to: int | None = None


class PageTopic(Model):
    topic: str
    quote: str


class PageMention(Model):
    name: str
    quote: str
    role: str | None = None
    relations: list[PageRelation] = []
    topics: list[PageTopic] = []


class PagePeople(Model):
    people: list[PageMention]


# The extract_person task's answer: the one named person, with the death year the page prints.
class PersonMention(PageMention):
    died: int | None = None


class PersonPeople(Model):
    people: list[PersonMention]


# A mention whose quotes were found in the page text: the cleaned name, its offsets and each kept relation's.
class Located(Model):
    name: str
    role: str | None = None
    span: Span
    relations: list[tuple[PageRelation, Span]] = []
    topics: list[tuple[str, Span]] = []


class LaneHit(Model):
    person_id: str
    name_key: str
    lane: LaneName
    rank: int
    score: float
    matched_on: str
    claim_ids: list[str] = []


class Considered(Model):
    person_key: str
    name: str
    stage: str
    kept: bool
    reason: str


class MatchFlag(Model):
    person_id: str
    other_person_id: str
    reason: str
    shared_fact: str | None = None


class Entry(Model):
    name_key: str
    person_ids: list[str]
    # The records a lane hit, in person_ids order; records added only for a shared name are not in it and never score.
    hit_person_ids: list[str] = []
    lane_ranks: dict[LaneName, int]
    claim_ids: list[str] = []
    flag: str | None = None
    # The records identity puts on the card: the hit records and the stored records sure or likely with one of them.
    card_person_ids: list[str] = []


class ScorePart(Model):
    feature: LaneName | Literal["belgian_years", "topic", "place", "seed_list"]
    rank: int
    points: float
    claim_ids: list[str] = []
    detail: str = ""


class CardFit(Model):
    tie_grade: TieGrade = "none"
    tie_claim_ids: list[str] = []
    place: PlaceFit = "none"
    role: RoleFit = "unknown"


class Candidate(Model):
    search_id: str
    person_id: str
    person_ids: list[str]
    section: Section
    rank: int
    score: float
    lane_ranks: dict[LaneName, int]
    reason_claim_ids: list[str] = []
    score_parts: list[ScorePart] = []
    hit_person_ids: list[str] = []
    cut_reason: CutReason | None = None
    card_person_ids: list[str] = []
    # 0 for tiers 1 and 2, else 1.
    group: int = 1
    # None for a candidate stored before the tiers.
    tier: int | None = None
    fit: CardFit | None = None
    aside: Aside | None = None


# One staff decision; detail holds what undo needs, ids and never contact values.
class Event(Model):
    id: str
    at: datetime
    kind: EventKind
    person_id: str | None = None
    other_person_id: str | None = None
    search_id: str | None = None
    rank: int | None = None
    section: Section | None = None
    import_id: str | None = None
    claim_id: str | None = None
    undoes: str | None = None
    detail: dict[str, Any] = {}
    user_id: None = None


# How a person reads on every staff page; present.py builds these and web/parts.py turns them into HTML.
class QuoteView(Model):
    text: str
    label: str
    href: str
    date: str


class ClaimView(Model):
    claim_id: str
    kind: ClaimKind
    what: str
    years: str = ""
    quote: QuoteView | None = None
    label: str
    href: str
    date: str
    is_new: bool = False
    source: str = ""
    url: str | None = None
    # The years in full when they have gaps, such as '2009, 2011–2012'.
    all_years: str = ""
    # The other claims of the line that Not correct hides together with its own claim.
    fold_ids: list[str] = []


class OrgView(Model):
    org: str
    years: str = ""


class PersonView(Model):
    person_id: str
    name: str
    role: str | None = None
    employer: str | None = None
    place: str | None = None
    lat: float | None = None
    lon: float | None = None
    # Whether the place is one the records state or the city of a recent employer.
    place_basis: Literal["stated", "employer"] | None = None
    orgs: list[OrgView] = []
    more_orgs: int = 0
    evidence: ClaimView | None = None
    status: ListStatus = "candidate"
    added: str | None = None
    new_facts: int = 0
    email: str | None = None
    phone: str | None = None
    # How many records not merged into one person the view combines.
    records: int = 1
    # The tie in words and the claim that shows it; None unless the page asked for the tie and it is strong or medium.
    tie: str | None = None
    tie_claim_id: str | None = None


# The person's latest decision while it can still be undone; claim_id names the fact or contact it concerns.
class LastView(Model):
    event_id: str
    kind: EventKind
    words: str
    claim_id: str | None = None
    separated: bool = False


# The card's reason line: the stored fact in at most 15 words with its source's short name and the source page link.
class ReasonView(Model):
    text: str
    source: str
    href: str


# One value in a Compare cell, linked when it has an href.
class CompareValue(Model):
    text: str
    href: str | None = None


# One Compare row: the values of each side up to three, how many more each side holds and whether the row differs.
class CompareRow(Model):
    field: str
    left: list[CompareValue] = []
    right: list[CompareValue] = []
    left_more: int = 0
    right_more: int = 0
    differs: bool = False


# Two records side by side: the hidden caption, the two column headings and the words of an empty left side.
class CompareView(Model):
    caption: str
    titles: tuple[str, str]
    left_none: str
    rows: list[CompareRow]


class CardView(Model):
    key: str
    section: Section
    person: PersonView
    state: CardState
    match: PersonView | None = None
    undo_event: LastView | None = None
    note: str | None = None
    note_href: str | None = None
    reason: ReasonView | None = None
    # The card's second line: the tie in words, then the place words.
    fit: str | None = None
    # The fact that set the person aside as outside or abroad: their place and its source.
    aside_line: ReasonView | None = None
    # The year of an old first record, for the line after the second line.
    old_year: int | None = None


# One heading of the new section: how many people stand under it and the key of the first shown card under it.
class ResultsHeading(Model):
    title: str
    count: int
    first_key: str


# One set-aside group: its title, how many people stand in it, the shown cards and the key of the first card not shown.
class AsideGroup(Model):
    key: str
    title: str
    count: int
    cards: list[CardView] = []
    shown: int = 0
    next_key: str | None = None


# network and new hold every kept person who is not skipped; cards are the ones the page shows, in order.
class ResultsView(Model):
    network: list[PersonView] = []
    new: list[PersonView] = []
    cards: list[CardView] = []
    total: int = 0
    shown: int = 0
    skipped_hidden: int = 0
    not_on_map: int = 0
    next_key: str | None = None
    # The view person id and card key of each kept person who is not skipped, in list order.
    order: list[tuple[str, str]] = []
    # The new section's headings in list order; empty when a person of the section has no tier.
    headings: list[ResultsHeading] = []
    matched: int = 0
    # The set-aside groups in GROUP_KEYS order, and the line over the list when nobody stands under the first heading.
    groups: list[AsideGroup] = []
    no_match: str | None = None


class NetworkFilter(Model):
    text: str = ""
    import_id: str | None = None
    new_only: bool = False


class NetworkView(Model):
    people: list[PersonView]
    total: int
    not_on_map: int
    shown: int
    new_facts: int = 0


class ContactView(Model):
    kind: Literal["email", "phone", "linkedin"]
    value: str | None = None
    claim: ClaimView | None = None
    found: bool = False
    url: str | None = None
    label: str | None = None
    href: str | None = None
    date: str | None = None
    removed: str | None = None


class FoldView(Model):
    count: int
    source: str
    orgs: list[str]


class TitlesView(Model):
    what: str
    source: str
    facts: list[ClaimView]


class FactGroup(Model):
    title: str
    facts: list[ClaimView]
    fold: FoldView | None = None
    titles: TitlesView | None = None


class RecordView(Model):
    record_id: str
    label: str
    href: str
    facts: int
    # Whether Not this person accepts the record: it is merged into the page's person or a possible match.
    separate: bool = False


class SummaryRow(Model):
    key: Literal["Studied", "Tie to Flanders", "Tie to Belgium", "Contact"]
    value: str
    years: str = ""
    claim_ids: list[str] = []


# The Person page's why block: the card's reason without its source, the tie in words and the place in words.
class WhyView(Model):
    reason: ReasonView | None = None
    tie: str
    place: str | None = None


class LookupView(Model):
    state: Literal["before", "running", "after", "stopped"]
    words: str | None = None


class ProfileView(Model):
    person: PersonView
    contact: list[ContactView]
    facts: list[FactGroup]
    found_as: list[RecordView]
    possible: list[PersonView]
    name_match: PersonView | None = None
    compares: list[CompareView] = []
    name_compare: CompareView | None = None
    last: LastView | None = None
    summary: list[SummaryRow] = []
    records: int = 1
    why: WhyView | None = None
    lookup: LookupView | None = None


class BackLink(Model):
    label: str
    href: str


class ListPlace(Model):
    position: int
    total: int
    previous: str | None = None
    next: str | None = None


class StepRun(Model):
    id: str
    search_id: str
    seq: int
    step: str
    status: StepStatus
    started_at: datetime
    ended_at: datetime | None = None
    input_model: str
    output_model: str | None = None
    contracts_version: str = CONTRACTS_VERSION
    cost_usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    model: str | None = None
    prompt_sha: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    traceback: str | None = None
    log: str = ""


class StepCall(Model):
    step_run_id: str
    seq: int
    kind: CallKind
    request: str
    status: int | None = None
    duration_ms: int
    response_sha: str | None = None
    response_path: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    error: str | None = None


class RequestError(Model):
    id: str
    route: str
    traceback: str
    at: datetime


# What /debug/stats and /debug/feedback show.
class StepStat(Model):
    step: str
    runs: int
    errors: int
    median_seconds: float | None
    slowest_seconds: float | None
    median_cost_usd: float
    median_calls: float


class SearchStat(Model):
    search_id: str
    question: str
    status: SearchStatus
    seconds: float | None
    cost_usd: float
    people: int
    first_person_seconds: float | None


class SearchFeedback(Model):
    search_id: str
    question: str
    kept: int
    cut: int
    added: int
    skipped: int
    added_ranks: list[int]
    added_by_lane: dict[LaneName, int]


class GeoArea(Model):
    place: str
    city: str
    lat: float
    lon: float
    radius_km: float


# What evidence reads of a question: its chips, the area of its place and the country it asks about.
class Question(Model):
    chips: Chips = Chips()
    area: GeoArea | None = None
    country: str | None = None


class LLMResult[T](Model):
    value: T
    model: str
    cost_usd: float
    tokens_in: int
    tokens_out: int
    billing: str


# Step models, in the order search.py runs them: parse, cities, seeds then the other lanes side by side with a publish as each ends but the last, resolve, rank, save.
class ParseIn(Model):
    question: str


class ParseOut(Model):
    chips: Chips


class LaneIn(Model):
    search_id: str
    chips: Chips
    depth: Depth = "quick"
    first_heading: int | None = None
    question: str = ""


class ScoutLead(Model):
    name: str
    role: str = ""
    employer: str = ""
    place: str = ""
    pages: list[str] = []


class ScoutLeads(Model):
    searches: list[str] = []
    people: list[ScoutLead] = []


class LaneOut(Model):
    lane: LaneName
    query: str
    total_seen: int
    hits: list[LaneHit] = []
    considered: list[Considered] = []


class ResolveIn(Model):
    outs: list[LaneOut]


class ResolveOut(Model):
    entries: list[Entry]
    flags: list[MatchFlag] = []


class RankIn(Model):
    entries: list[Entry]
    chips: Chips
    verdicts: dict[str, FitVerdict] = {}
    unsure: list[str] = []


class RankOut(Model):
    candidates: list[Candidate]


# The fit step: the model says which stored people fit the question; verdicts are keyed by candidate person_id.
class FitIn(Model):
    question: str
    chips: Chips


class FitOut(Model):
    verdicts: dict[str, FitVerdict] = {}
    unsure: list[str] = []
    note: str = ""


class FitRow(Model):
    n: int
    fit: FitVerdict


class FitAnswer(Model):
    people: list[FitRow] = []


class SaveIn(Model):
    candidates: list[Candidate]
    flags: list[MatchFlag] = []


class SaveOut(Model):
    count: int


# The publish step after each lane but the last, and how far a search is.
class PublishIn(Model):
    # The lanes whose outputs are published; the outputs themselves are on the lanes' own step rows.
    lanes: list[LaneName]
    chips: Chips


class PublishOut(Model):
    count: int


class SearchProgress(Model):
    status: SearchStatus
    people: int
    version: int


# The one step of the lionet-orgs job.
class OrgsIn(Model):
    ids: list[str]


class OrgsOut(Model):
    orgs: list[Org]


# The one step of the lionet-orgs --places job.
class PlacesIn(Model):
    pass


class CitiesIn(Model):
    pass


class CitiesOut(Model):
    names: int


class PlacesOut(Model):
    orgs: int
    claims: int


# The one step of the lionet-orgs --deaths job.
class DeathsIn(Model):
    pass


class DeathsOut(Model):
    pages: int
    deaths: int


# The one step of the lionet-orgs --match job.
class OrgMatchIn(Model):
    pace_s: float = 0.2
    person_ids: list[str] | None = None
    most: int | None = None


class OrgMatchOut(Model):
    asked: int
    chosen: int
    linked: int
    failed: int
    left: int = 0


# The one step of the lionet-seed job.
class SeedIn(Model):
    pass


class SeedOut(Model):
    rows: int
    changed: int


# The one step of the lionet-enrich job: one lookup per person and kind.
class EnrichIn(Model):
    kinds: list[LookupKind]
    limit: int


class Lookup(Model):
    person_id: str
    kind: LookupKind
    verdict: Verdict | LookupOutcome
    detail: str


class EnrichOut(Model):
    lookups: list[Lookup]
    stopped: str = ""
    waiting: int = 0


# The deepen step: one web lookup per chosen person, its answer the pages to read.
class LookupPage(Model):
    url: str
    kind: Literal["employer", "own", "other"]
    why: str


class LookupAnswer(Model):
    pages: list[LookupPage] = []
    died: int | None = None
    searches: list[str] = []


class DeepenIn(Model):
    chips: Chips
    skip: list[str] = []
    used: int = 0


class LookupIn(Model):
    person_id: str


class DeepenOut(Model):
    lookups: list[Lookup] = []
    claim_ids: list[str] = []
    note: str = ""
    picked: list[str] = []
    gaps: int = 0


# The one step of the lionet-index job: the stored copy of US authors with a Belgian affiliation.
class IndexIn(Model):
    pass


class IndexOut(Model):
    pages: int
    authors: int
    new: int
    skipped: int
    malformed: int
    stopped: str = ""


class GoldPick(Model):
    case_id: str
    name: str
    gold_tie: GoldTie
    openalex_id: str | None = None
    reachable: bool | None = None
    reach_evidence: str = ""
    sources: list[str] = []


class GoldCase(Model):
    id: str
    question: str
    source_url: str | None = None
    picks: list[GoldPick]


class PickResult(Model):
    case_id: str
    name: str
    verdict: PickVerdict
    section: Section | None = None
    rank: int | None = None
    gold_tie: GoldTie
    belgian: str = ""
    lanes: str = ""
    lost_step: str = ""
    lost_reason: str = ""


class TopCard(Model):
    position: int
    section: Section
    rank: int
    name: str
    lanes: str
    quote: str
    belgian: str


class CaseResult(Model):
    case_id: str
    group: GoldGroup
    question: str
    chips: str
    search_id: str
    status: SearchStatus
    http_cost_usd: float = 0.0
    llm_cost_usd: float = 0.0
    picks: list[PickResult]
    top: list[TopCard]
    failed_lanes: list[str] = []


# The CSV import: the columns it reads, the profile URL form it shares with the LinkedIn lane, its rows and steps.
IMPORT_COLUMNS = ("name", "email", "phone", "organization", "role", "city", "state", "country", "linkedin_url", "orcid")
# The Lionet export's last column, the address of the person's page; the import reads it to recognize the person.
PROFILE_COLUMN = "profile"
ImportStatus = Literal["preview", "confirmed", "discarded"]
ImportOutcome = Literal["new", "update", "name_match", "skipped"]


def profile_url(url: str) -> str:
    """The profile URL on https and www.linkedin.com, without query, fragment or trailing slash.

    Any linkedin.com host, such as be.linkedin.com, becomes www.linkedin.com.
    """
    parts = urlsplit(url.strip() if "//" in url else f"//{url.strip()}")
    host = parts.netloc.lower()
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        host = "www.linkedin.com"
    return f"https://{host}{parts.path.rstrip('/')}"


class ImportRecord(Model):
    id: str
    filename: str
    uploaded_at: datetime
    status: ImportStatus
    text: str
    summary: dict[str, Any] = {}
    confirmed_at: datetime | None = None


class ImportRow(Model):
    n: int
    name: str
    outcome: ImportOutcome
    # The network person a name or an identifier matched; after confirm, the person the row became part of.
    person_id: str | None = None
    message: str = ""
    cells: dict[str, str] = {}
    lat: float | None = None
    lon: float | None = None


class ImportPreview(Model):
    import_id: str
    filename: str
    status: ImportStatus
    rows: list[ImportRow]
    ignored_columns: list[str] = []
    counts: dict[str, int]


# The import's two steps; the output holds counts only, so no contact value reaches the step payloads.
class ImportStepIn(Model):
    import_id: str
    merge_rows: list[int] = []


class ImportStepOut(Model):
    counts: dict[str, int]
