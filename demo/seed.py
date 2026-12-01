"""Build the demo database in LIONET_VAR from cast.json: people with facts, the network and the past searches."""
import hashlib
import shutil
import sys
from datetime import datetime, timedelta

from lionet import network, orgs
from lionet.contracts import Chips, ClaimDraft, Identifier, Source
from lionet.store import Store
from lionet.worker import Worker, now
from serve import CAST, DemoLLM, demo_id, install, settings, slug
from tests.helpers import save_recorded_orgs


def page_of(person: dict) -> tuple[Source, dict[str, str]]:
    """The made-up profile page of a person and the sentence each fact quotes."""
    where = ", ".join(p for p in (person["city"], person["state"] or "Belgium") if p)
    lines = {
        "role": f"{person['name']} is {person['role']} at {person['employer']}.",
        "location": f"Based in {where}.",
        "school": f"{person['degree']}, {person['school']}.",
        "topic": f"Works on {person['topic']}.",
    }
    text = " ".join(lines.values())
    url = f"https://example.org/people/{slug(person['name'])}"
    source = Source(id=hashlib.sha1(f"page\0{url}".encode()).hexdigest(), kind="page", url=url,
                    title=f"{person['name']} | {person['employer']}", text=text,
                    content_hash=hashlib.sha256(text.encode()).hexdigest(), source_date="2026-10-15",
                    date_method="page_date", fetched_at=datetime(2026, 11, 20, 12, 0))
    return source, lines


def drafts(person: dict, person_id: str) -> list[ClaimDraft]:
    """A role, employer, location, school and topic claim, each quoting its sentence of the profile page."""
    source, lines = page_of(person)

    def claim(line: str, **fields) -> ClaimDraft:
        start = source.text.index(lines[line])
        return ClaimDraft(person_id=person_id, quote=lines[line], quote_start=start, quote_end=start + len(lines[line]),
                          source=source, claim_date="2026-10-15", date_precision="day", date_method="page_date",
                          **fields)

    where = ", ".join(p for p in (person["city"], person["state"] or "Belgium") if p)
    return [
        claim("role", kind="role", value=person["role"]),
        claim("role", kind="affiliation", relation="works_at", org_id=orgs.org_id(person["employer"]),
              value=person["employer"]),
        claim("location", kind="location", relation="lives_in", value=where, lat=person["lat"], lon=person["lon"]),
        claim("school", kind="affiliation", relation="studied_at", org_id=orgs.org_id(person["school"]),
              value=person["school"]),
        claim("topic", kind="topic", value=person["topic"]),
    ]


def main() -> int:
    found = settings()
    if found.var_dir == (found.root / "var").resolve():
        sys.exit("Set LIONET_VAR to the demo folder; the seed never writes to var/.")
    shutil.rmtree(found.var_dir, ignore_errors=True)
    found.var_dir.mkdir(parents=True)
    store = Store(found.db_path)
    store.migrate()
    if (job := save_recorded_orgs(store, found)).status != "done":
        sys.exit(f"the recorded org facts did not load: {job.error}")
    ids, seen = {}, now() - timedelta(days=400)
    for person in CAST["people"]:
        row = store.resolve_person([Identifier(scheme="import", value=demo_id(person["name"]))], person["name"])
        for draft in drafts(person, row.id):
            store.upsert_claim(draft, at=seen)
        ids[person["name"]] = row.id
    for person in sorted(CAST["people"], key=lambda p: -p.get("network_days", 0)):
        if "network_days" in person:
            network.add(store, [ids[person["name"]]], via="search", now=now() - timedelta(days=person["network_days"]))
    install()
    worker = Worker(store, found, DemoLLM(), http=None)
    for past in CAST["searches"][1:]:
        chips = Chips.model_validate(past["chips"])
        done = worker.execute(worker.create_search(past["question"], chips, "parsed").id)
        if done.status != "done":
            sys.exit(f"the past search {past['question']!r} ended {done.status}: {done.error}")
        when = (now() - timedelta(days=past["days_ago"])).isoformat()
        store.conn.execute("UPDATE searches SET created_at = ?, finished_at = ? WHERE id = ?", (when, when, done.id))
        store.conn.commit()
    worker.shutdown()
    store.close()
    print(f"{len(ids)} people, {sum('network_days' in p for p in CAST['people'])} in the network, "
          f"{len(CAST['searches']) - 1} past searches in {found.db_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
