"""The lane contract and the registry search.py runs, one step lane:<name> per lane."""
from typing import Protocol

from lionet.contracts import LaneIn, LaneName, LaneOut
from lionet.lanes import linkedin, openalex, scout, seeds, web, web_topic
from lionet.steps import StepContext


class Lane(Protocol):
    name: LaneName

    def run(self, ctx: StepContext, inp: LaneIn) -> LaneOut: ...


LANES: list[Lane] = [seeds, openalex, web, web_topic, scout, linkedin]
