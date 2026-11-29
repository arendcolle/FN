"""lionet-orgs: refresh the facts of every org in data/org_aliases.csv as one recorded job."""
import argparse
import sys

from lionet import extract, geo, orgs
from lionet.config import Settings, from_env
from lionet.contracts import DeathsIn, DeathsOut, HttpClient, OrgMatchIn, OrgMatchOut, OrgsIn, PlacesIn, PlacesOut, Search
from lionet.net import Client
from lionet.steps import StepContext, run_step
from lionet.store import Store
from lionet.worker import Worker

PLACES_JOB = "lionet-orgs --places"
MATCH_JOB = "lionet-orgs --match"
DEATHS_JOB = "lionet-orgs --deaths"


def job_steps(ctx: StepContext, _: Search) -> None:
    run_step(ctx, "orgs", orgs.run, OrgsIn(ids=orgs.ids()))


def refresh(store: Store, settings: Settings, http: HttpClient) -> Search:
    """Run lionet-orgs as a job: one searches row of kind job with one orgs step over every alias-file id.

    Returns the ended job; a failed fetch leaves it failed, with the error on its orgs step.
    """
    worker = Worker(store, settings, llm=None, http=http)
    try:
        return worker.execute(worker.create_search("lionet-orgs", kind="job").id, job_steps)
    finally:
        worker.shutdown()


def places(ctx: StepContext, _: PlacesIn) -> PlacesOut:
    """Fill org cities from stored OpenAlex records and give stored place claims the coordinates geo finds.

    Raises RuntimeError without an HTTP client, which fetches the city index.
    """
    if ctx.http is None:
        raise RuntimeError("lionet-orgs --places needs an HTTP client")
    return PlacesOut(orgs=orgs.backfill_places(ctx.store), claims=extract.locate_stored(ctx.store, geo.cities(ctx.http)))


def fill_places(store: Store, settings: Settings, http: HttpClient) -> Search:
    """Run lionet-orgs --places as a job: one searches row of kind job with one places step; returns the ended job."""
    worker = Worker(store, settings, llm=None, http=http)
    try:
        return worker.execute(worker.create_search(PLACES_JOB, kind="job").id,
                              lambda ctx, _: run_step(ctx, "places", places, PlacesIn()))
    finally:
        worker.shutdown()


def match_names(store: Store, settings: Settings, http: HttpClient) -> Search:
    """Run lionet-orgs --match as a job: one searches row of kind job with one match step; returns the ended job."""
    worker = Worker(store, settings, llm=None, http=http)
    try:
        return worker.execute(worker.create_search(MATCH_JOB, kind="job").id,
                              lambda ctx, _: run_step(ctx, "match", orgs.match, OrgMatchIn()))
    finally:
        worker.shutdown()


def deaths(ctx: StepContext, _: DeathsIn) -> DeathsOut:
    """Store a death claim for each person whose own entry on a stored page states a death."""
    return extract.deaths_stored(ctx.store, ctx.now().date())


def fill_deaths(store: Store, settings: Settings, _: HttpClient) -> Search:
    """Run lionet-orgs --deaths as a job: one searches row of kind job with one deaths step; returns the ended job."""
    worker = Worker(store, settings, llm=None, http=None)
    try:
        return worker.execute(worker.create_search(DEATHS_JOB, kind="job").id,
                              lambda ctx, _: run_step(ctx, "deaths", deaths, DeathsIn()))
    finally:
        worker.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(prog="lionet-orgs")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--places", action="store_true",
                       help="fill org cities from stored OpenAlex records and locate stored place claims")
    flags.add_argument("--match", action="store_true",
                       help="ask ROR for the organization of each employer name and link it to the claims")
    flags.add_argument("--deaths", action="store_true",
                       help="store a death claim for each person whose own entry on a stored page states a death")
    args = parser.parse_args()
    run = fill_places if args.places else match_names if args.match else fill_deaths if args.deaths else refresh
    settings = from_env()
    store = Store(settings.db_path)
    store.migrate()
    job = run(store, settings, Client(settings))
    step = next(iter(store.list_steps(job.id)), None)
    if job.status == "done" and job.question == PLACES_JOB:
        out = PlacesOut.model_validate_json(store.get_payload(step.id)[1])
        print(f"lionet-orgs --places job {job.id} done: {out.orgs} orgs got a city, {out.claims} place claims got "
              f"coordinates in {settings.db_path}")
    elif job.status == "done" and job.question == MATCH_JOB:
        out = OrgMatchOut.model_validate_json(store.get_payload(step.id)[1])
        print(f"lionet-orgs --match job {job.id} done: {out.asked} names asked, {out.chosen} chosen, {out.linked} claims "
              f"linked, {out.failed} failed in {settings.db_path}")
    elif job.status == "done" and job.question == DEATHS_JOB:
        out = DeathsOut.model_validate_json(store.get_payload(step.id)[1])
        print(f"lionet-orgs --deaths job {job.id} done: {out.deaths} death claims on {out.pages} pages")
    elif job.status == "done":
        print(f"lionet-orgs job {job.id} done: {len(orgs.ids())} orgs saved into {settings.db_path}")
    else:
        print(f"lionet-orgs job {job.id} {job.status}: " + (f"{step.error_type}: {step.error_message}" if step else str(job.error)))
    store.close()
    return 0 if job.status == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
