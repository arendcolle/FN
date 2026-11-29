"""The search lifecycle on one worker thread, and the startup sweep."""
import logging
import subprocess
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from lionet import search
from lionet.config import Settings
from lionet.contracts import ChipOrigin, Chips, HttpClient, Search, SearchKind
from lionet.llm import StructuredLLM
from lionet.steps import StepContext, redact
from lionet.store import Store

log = logging.getLogger("lionet.worker")


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid.uuid4())


def code_state(root: Path) -> tuple[str | None, bool]:
    """The git sha of root and whether its tree has changes; (None, False) when git fails."""
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None, False
    return sha.stdout.strip(), bool(status.stdout.strip())


class Worker:
    def __init__(self, store: Store, settings: Settings, llm: StructuredLLM | None, http: HttpClient | None = None):
        self.store = store
        self.settings = settings
        self.llm = llm
        self.http = http
        self.boot_id = new_id()
        self.code_sha, self.dirty = code_state(settings.root)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lionet-worker")

    def create_search(
        self, question: str, chips: Chips | None = None, chips_origin: ChipOrigin | None = None,
        rerun_of: str | None = None, kind: SearchKind = "search",
    ) -> Search:
        """Store a queued search, or job, stamped with this boot, the code state and the settings."""
        found = Search(
            id=new_id(), kind=kind, question=question, chips=chips, chips_origin=chips_origin, status="queued",
            created_at=now(), rerun_of=rerun_of, code_sha=self.code_sha, dirty=self.dirty,
            llm_mode=self.settings.llm_mode, boot_id=self.boot_id,
            settings_json=redact(self.settings.model_dump_json(), self.settings.secrets()),
        )
        self.store.create_search(found)
        return found

    def submit(self, search_id: str, workflow: Callable[[StepContext, Search], None] | None = None) -> Future[Search]:
        """Queue the search on the worker thread, with workflow when given; an exception that escapes execute is
        logged redacted."""
        future = self.pool.submit(self.execute, search_id, workflow)
        future.add_done_callback(lambda done: self._log_escape(search_id, done))
        return future

    def _log_escape(self, search_id: str, done: Future[Search]) -> None:
        exc = done.exception()
        if exc is not None:
            error = redact("".join(traceback.format_exception(exc)), self.settings.secrets())
            log.error("search %s crashed outside its guard\n%s", search_id, error)

    def execute(self, search_id: str, workflow: Callable[[StepContext, Search], None] | None = None) -> Search:
        """Run one search to its end with workflow, the Quick steps by default, and return it.

        Any exception inside the run marks the search failed with the redacted traceback.
        Raises LookupError when no search has this id.
        """
        found = self.store.get_search(search_id)
        if found is None:
            raise LookupError(f"no search {search_id}")
        self.store.set_search_status(search_id, "running")
        ctx = StepContext(
            search_id=search_id, store=self.store, llm=self.llm, http=self.http, now=now, new_id=new_id,
            log=logging.getLogger("lionet.step"), settings=self.settings,
        )
        then = None
        try:
            if workflow is None:
                then = search.run(ctx, found)
            else:
                workflow(ctx, found)
        except Exception:
            error = redact(traceback.format_exc(), self.settings.secrets())
            log.error("search %s failed\n%s", search_id, error)
            self.store.set_search_status(search_id, "failed", error=error, finished_at=now())
        else:
            self.store.set_search_status(search_id, "done", finished_at=now())
            if then is not None:
                self.run_after_done(search_id, then)
        return self.store.get_search(search_id)

    def run_after_done(self, search_id: str, then: Callable[[], None]) -> None:
        """Run the lookups that follow a done search; a failure is logged redacted and the search stays done."""
        try:
            then()
        except Exception:
            error = redact(traceback.format_exc(), self.settings.secrets())
            log.error("search %s: the lookups after done failed\n%s", search_id, error)

    def sweep(self) -> list[str]:
        """Mark searches left queued or running by an earlier boot interrupted."""
        return self.store.sweep(self.boot_id, now())

    def shutdown(self) -> None:
        """Close the worker thread's connection, then wait for the pool to stop."""
        self.pool.submit(self.store.close)
        self.pool.shutdown(wait=True)
