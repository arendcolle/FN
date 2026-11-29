"""Reads a web page itself: robots.txt first, a fetch through net.Client, then the page's text with the standard library."""
import ipaddress
import json
import re
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from urllib.robotparser import RobotFileParser

from lionet.net import CacheMiss, HttpError
from lionet.steps import StepContext, fan_out

MAX_CHARS = 40_000
MIN_CHARS = 300
PDF_SECONDS = 20
MAX_REDIRECTS = 3
WORKERS = 6
PAUSE_S = 0.5
AGENT = "Lionet"
USER_AGENT = "Lionet/0.1"
SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "template", "iframe"}
BLOCKS = {"p", "div", "li", "br", "tr", "td", "dd", "dt", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
          "main", "blockquote"}
MAIN = {"main", "article"}
DATE_KEYS = ("article:modified_time", "og:updated_time", "datemodified", "article:published_time", "datepublished", "date")
LINK_TARGETS = ("mailto:", "tel:")
ROBOTS_ERROR = "robots.txt could not be read"
ROBOTS: dict[str, RobotFileParser] = {}
_LOCK = threading.Lock()
_HOST_LOCKS: dict[str, threading.Lock] = {}


@dataclass(frozen=True)
class Read:
    url: str
    title: str | None
    text: str | None
    failed: str | None
    truncated: bool = False
    published: str | None = None
    # True when a later read may succeed: a fetch error or a robots.txt that could not be read.
    retry: bool = False


def _shown(target: str, text: str, mail: bool) -> bool:
    """Whether a link's text shows its mail or phone target: casefolded for mail, by digits for a phone."""
    if mail:
        return target.casefold() in text.casefold()
    return re.sub(r"\D", "", target) in re.sub(r"\D", "", text)


class _Text(HTMLParser):
    """Collects the title, the whole body's lines and the lines inside main or article.

    A mailto: or tel: link whose text does not show its target gets the target after its text.
    """

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.main = 0
        self.in_title = False
        self.title: list[str] = []
        self.body: list[str] = []
        self.inside: list[str] = []
        self.line: list[str] = []
        self.main_line: list[str] = []
        self.link: tuple[str, bool] | None = None
        self.link_text: list[str] = []

    def _break(self) -> None:
        for parts, lines in ((self.line, self.body), (self.main_line, self.inside)):
            if line := " ".join("".join(parts).split()):
                lines.append(line)
            parts.clear()

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif self.skip:
            return
        if tag == "title":
            self.in_title = True
        if tag in BLOCKS:
            self._break()
        if tag in MAIN:
            self.main += 1
        if tag == "a":
            href = (dict(attrs).get("href") or "").strip()
            prefix = next((p for p in LINK_TARGETS if href.lower().startswith(p)), None)
            target = unquote(href[len(prefix):].split("?")[0]).strip() if prefix else ""
            self.link, self.link_text = ((target, prefix == "mailto:") if target else None), []

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        if tag in BLOCKS:
            self._break()
        if tag in MAIN:
            self.main = max(self.main - 1, 0)
        if tag == "a" and self.link:
            target, mail = self.link
            if not _shown(target, "".join(self.link_text), mail):
                self.line.append(f" {target}")
                if self.main:
                    self.main_line.append(f" {target}")
            self.link = None

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title.append(data)
            return
        self.line.append(data)
        if self.link:
            self.link_text.append(data)
        if self.main:
            self.main_line.append(data)


def html_text(html: str) -> tuple[str | None, str]:
    """The page's title and its text, one line per block.

    The text is what stands inside main or article when that has at least MIN_CHARS characters, else the whole
    body. Script, style, navigation, header, footer, aside and form text is left out.
    """
    parser = _Text()
    parser.feed(html)
    parser.close()
    parser._break()
    body, inside = "\n".join(parser.body), "\n".join(parser.inside)
    return " ".join("".join(parser.title).split()) or None, inside if len(inside) >= MIN_CHARS else body


def _robots(ctx: StepContext, root: str) -> RobotFileParser:
    """The parsed robots.txt of scheme://host, fetched once per process; raises HttpError when it cannot be read."""
    with _LOCK:
        lock = _HOST_LOCKS.setdefault(root, threading.Lock())
    with lock:
        if root in ROBOTS:
            return ROBOTS[root]
        parser = RobotFileParser()
        try:
            parser.parse(ctx.http.get(f"{root}/robots.txt", redirects=MAX_REDIRECTS, agent=USER_AGENT,
                                      check=lambda hop: _public_hop(ctx, hop)).text.splitlines())
        except HttpError as exc:
            if exc.status in (401, 403):
                parser.parse(["User-agent: *", "Disallow: /"])
            elif isinstance(exc, CacheMiss) or (exc.status is not None and 400 <= exc.status < 500):
                # A replay sends nothing, so a robots.txt that was never cached (a 404 is not) forbids nothing.
                parser.parse([])
            else:
                raise
        ROBOTS[root] = parser
        return parser


def addresses(host: str) -> list[str]:
    """The IP addresses the host name resolves to; empty when it does not resolve."""
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})
    except OSError:
        return []


def public(url: str, resolve: bool = True) -> bool:
    """Whether the address points at the public internet: no loopback, private, link-local or reserved host.

    An IP literal is judged as written and a name by every address it resolves to; localhost and a name without
    a dot never pass. A name that does not resolve passes, as the fetch itself then fails. Without resolve
    (a replay, which sends nothing) a name is not looked up.
    """
    host = (urlsplit(url).hostname or "").strip("[]").lower()
    if not host:
        return False
    try:
        found = [ipaddress.ip_address(host)]
    except ValueError:
        if host == "localhost" or host.endswith(".localhost") or "." not in host:
            return False
        found = [ipaddress.ip_address(a.split("%")[0]) for a in addresses(host)] if resolve else []
    return all(a.is_global for a in found)


def _public_hop(ctx: StepContext, url: str) -> None:
    """Refuse a redirect of robots.txt to a local or private address."""
    if not public(url, ctx.settings.http_mode != "replay"):
        raise HttpError(f"redirected to {url}: a local or private address")


def allowed(ctx: StepContext, url: str) -> str | None:
    """None when Lionet may fetch url, else the reason: a local or private address, or what robots.txt says."""
    if not public(url, ctx.settings.http_mode != "replay"):
        return "a local or private address"
    parts = urlsplit(url)
    try:
        parser = _robots(ctx, f"{parts.scheme}://{parts.netloc}")
    except HttpError as exc:
        return f"{ROBOTS_ERROR}: {exc}"
    return None if parser.can_fetch(AGENT, url) else "robots.txt disallows it"


class _Dates(HTMLParser):
    """Collects the dates a page states about itself in its meta tags, by key."""

    def __init__(self):
        super().__init__()
        self.found: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        given = dict(attrs)
        key = (given.get("property") or given.get("name") or given.get("itemprop") or "").casefold()
        when = re.match(r"\d{4}-\d{2}-\d{2}", given.get("content") or "")
        if key in DATE_KEYS and when and _is_day(when.group(0)):
            self.found.setdefault(key, when.group(0))


def _is_day(text: str) -> bool:
    """Whether text is a calendar day between 1990 and 2100."""
    try:
        return 1990 <= date.fromisoformat(text).year <= 2100
    except ValueError:
        return False


def page_date(html: str) -> str | None:
    """The day a page says it was changed or published, as YYYY-MM-DD from its meta tags, or None."""
    parser = _Dates()
    parser.feed(html)
    return next((parser.found[key] for key in DATE_KEYS if key in parser.found), None)


def _guard(ctx: StepContext, url: str) -> None:
    """Refuse a redirect hop Lionet may not fetch, as allowed() refuses a first address."""
    if reason := allowed(ctx, url):
        raise HttpError(f"redirected to {url}: {reason}")


def pdf_read(url: str, body: bytes) -> Read:
    """The text, title and date of a PDF read in a child process, or the reason it could not be read."""
    try:
        done = subprocess.run([sys.executable, "-m", "lionet.pdftext", str(MAX_CHARS)], input=body, capture_output=True,
                              timeout=PDF_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return Read(url, None, None, f"a PDF that took over {PDF_SECONDS}s to read")
    try:
        got = json.loads(done.stdout)
    except ValueError:
        got = None
    if done.returncode or not isinstance(got, dict) or "error" in got:
        lines = [line for line in done.stderr.decode(errors="replace").splitlines() if line.strip()]
        error = str(got["error"]) if isinstance(got, dict) and "error" in got else (
            lines[-1] if lines else f"the reader ended with status {done.returncode}")
        return Read(url, None, None, f"a PDF that could not be read: {' '.join(error.split())[:120]}")
    text = got["text"]
    if len(text) < MIN_CHARS:
        return Read(url, got["title"], None, f"a PDF with {len(text)} characters of text, under {MIN_CHARS}")
    published = next((d for d in (got["modified"], got["created"]) if d and _is_day(d)), None)
    return Read(url, got["title"], text[:MAX_CHARS], None, len(text) > MAX_CHARS or got["more"], published)


def read(ctx: StepContext, url: str) -> Read:
    """Fetch url after the robots.txt check and return its text, or the reason it could not be read."""
    if reason := allowed(ctx, url):
        return Read(url, None, None, reason, retry=reason.startswith(ROBOTS_ERROR))
    try:
        body = ctx.http.get(url, redirects=MAX_REDIRECTS, agent=USER_AGENT, check=lambda hop: _guard(ctx, hop)).content
    except HttpError as exc:
        # A timeout, a 429 or a server error may pass; a refusal (another 4xx, a refused redirect) will not.
        again = "redirected to" not in str(exc) if exc.status is None else exc.status == 429 or exc.status >= 500
        return Read(url, None, None, str(exc), retry=again)
    if body.startswith(b"%PDF-"):
        return pdf_read(url, body)
    try:
        html = body.decode("utf-8")
    except UnicodeDecodeError:
        html = body.decode("cp1252", errors="replace")
    title, text = html_text(html)
    if len(text) < MIN_CHARS:
        return Read(url, title, None, f"{len(text)} characters of text, under {MIN_CHARS}")
    return Read(url, title, text[:MAX_CHARS], None, len(text) > MAX_CHARS, page_date(html))


def read_all(ctx: StepContext, urls: list[str]) -> list[Read]:
    """read for each url, in url order; an exception becomes that url's failure.

    Hosts are read side by side on WORKERS threads. The pages of one host are read one after another with
    PAUSE_S seconds between them, so a site is not asked for several pages at once; a replay sends nothing and
    does not pause.
    """
    hosts: dict[str, list[int]] = {}
    for at, url in enumerate(urls):
        hosts.setdefault(urlsplit(url).netloc, []).append(at)

    def one_host(places: list[int]) -> list[Read]:
        found = []
        for n, at in enumerate(places):
            if n and ctx.settings.http_mode != "replay":
                time.sleep(PAUSE_S)
            try:
                found.append(read(ctx, urls[at]))
            except Exception as exc:  # noqa: BLE001 one page's error must not lose the host's other pages
                found.append(Read(urls[at], None, None, f"{type(exc).__name__}: {exc}", retry=True))
        return found

    reads: dict[int, Read] = {}
    for places, result in zip(hosts.values(), fan_out(one_host, list(hosts.values()), WORKERS)):
        for n, at in enumerate(places):
            reads[at] = (Read(urls[at], None, None, f"{type(result).__name__}: {result}", retry=True)
                         if isinstance(result, Exception) else result[n])
    return [reads[at] for at in range(len(urls))]


def _last_word(name: str) -> str | None:
    words = name.split()
    return words[-1] if words else None


def windows(text: str, names: list[str], *, around: int = 1500, limit: int = 12_000) -> str:
    """The parts of text within `around` characters of a name's last word, in page order, joined by a line of …

    A text of at most `limit` characters comes back unchanged. A text with none of the names comes back as its
    first `limit` characters. Parts start and end at line ends, or inside a line far longer than the window,
    and are copied character for character; the result is cut to `limit` characters at a line end.
    """
    if len(text) <= limit:
        return text
    words = [re.escape(w) for n in names if (w := _last_word(n))]
    hits = list(re.finditer(rf"\b(?:{'|'.join(words)})\b", text, re.IGNORECASE)) if words else []
    if not hits:
        return text[:limit]
    spans: list[list[int]] = []
    for hit in hits:
        start = text.rfind("\n", 0, max(hit.start() - around, 0)) + 1
        end = text.find("\n", hit.end() + around)
        end = len(text) if end == -1 else end
        # A line far longer than the window is cut inside the line, so the name always stays in its part.
        start = hit.start() - around if hit.start() - start > 2 * around else start
        end = hit.end() + around if end - hit.end() > 2 * around else end
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    joined = "\n…\n".join(text[a:b] for a, b in spans)
    if len(joined) <= limit:
        return joined
    cut = joined.rfind("\n", 0, limit + 1)
    return joined[:cut] if cut > 0 else joined[:limit]
