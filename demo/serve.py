"""Serve Lionet on the demo database, with fake lanes and a canned model, so a search costs nothing."""
import json
import os
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import uvicorn
from lionet import config, search
from lionet.contracts import Chips, FitAnswer, FitRow, LaneHit, LaneIn, LaneOut, LLMResult
from lionet.web.app import create_app
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
CAST = json.loads((HERE / "cast.json").read_text(encoding="utf-8"))
# Seconds each lane waits before it answers, so the progress screen shows and the list fills in two steps.
DELAYS = {"seeds": 2.0, "web": 5.0}


def searches() -> dict[str, dict]:
    """Every search in the cast by question; its hits in rank order."""
    return {s["question"]: s for s in CAST["searches"]}


class DemoLLM:
    """Answers the parse task with the cast's filters and the fit task with yes for everyone; any other task raises."""

    def structured[T: BaseModel](self, task: str, data: dict[str, str], schema: type[T]) -> LLMResult[T]:
        if task == "parse":
            value = Chips.model_validate(searches()[data["question"]]["chips"])
        elif task == "fit":
            value = FitAnswer(people=[FitRow(n=n, fit="yes") for n in range(1, 21)])
        else:
            raise RuntimeError(f"the demo model has no answer for task {task!r}")
        return LLMResult(value=value, model="demo", cost_usd=0.0, tokens_in=0, tokens_out=0, billing="demo")


def lane(name: str, part: int):
    """A lane that returns its share of the search's hits after its delay: the first third, or the rest."""
    def run(ctx, inp: LaneIn) -> LaneOut:
        time.sleep(DELAYS[name])
        names = searches().get(inp.question, {}).get("hits", [])
        first = len(names) // 3 + 1
        mine = names[:first] if part == 0 else names[first:]
        ids = ctx.store.person_ids_by_identifier("import", [demo_id(n) for n in mine])
        people = ctx.store.get_persons(list(ids.values()))
        hits = []
        for rank, person_name in enumerate(mine, 1 + (0 if part == 0 else first)):
            person = people[ids[demo_id(person_name)]]
            hits.append(LaneHit(person_id=person.id, name_key=person.name_key, lane=name, rank=rank,
                                score=1.0 - rank / 100, matched_on=inp.question))
        return LaneOut(lane=name, query=inp.question, total_seen=len(mine) * 7, hits=hits)
    return SimpleNamespace(name=name, run=run)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def demo_id(name: str) -> str:
    """The identifier value of a cast member; scheme import, which no tie, cut or link rule reads."""
    return f"demo:{slug(name)}"


def settings() -> config.Settings:
    """The demo folder and port from LIONET_VAR and LIONET_PORT, with no keys."""
    return config.Settings(var_dir=Path(os.environ["LIONET_VAR"]).resolve(),
                           port=int(os.environ.get("LIONET_PORT", 8766)), scout=False)


def install() -> None:
    """Swap the search's lanes for the fake ones."""
    search.LANES = [lane("seeds", 0), lane("web", 1)]


def main() -> None:
    found = settings()
    install()
    uvicorn.run(create_app(found, DemoLLM(), http=None), host=found.host, port=found.port, log_config=None)


if __name__ == "__main__":
    sys.exit(main())
