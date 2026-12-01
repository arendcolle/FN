import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "demo"))

# The demo folder is not a package, so its modules import after the path above.
import seed
import serve
from lionet import search
from lionet.contracts import FitOut
from lionet.store import Store
from lionet.worker import Worker


class DemoSearchTest(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="lionet-demo-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        patches = [mock.patch.dict(os.environ, {"LIONET_VAR": str(folder / "var")}),
                   mock.patch.dict(serve.DELAYS, {"seeds": 0, "web": 0}),
                   # The seed swaps in the fake lanes; this puts the real ones back for the tests after this one.
                   mock.patch.object(search, "LANES", search.LANES)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_demo_search_runs_with_no_step_errors_and_fills_both_sections(self):
        """The demo question runs every step without an error, the fit step gives a verdict for every hit, and the
        results hold the cast's network hits under In your network and the rest under New."""
        with mock.patch("builtins.print"):
            self.assertEqual(seed.main(), 0)
        settings = serve.settings()
        store = Store(settings.db_path)
        self.addCleanup(store.close)
        worker = Worker(store, settings, serve.DemoLLM(), http=None)
        self.addCleanup(worker.shutdown)
        demo = serve.CAST["searches"][0]
        found = worker.execute(worker.create_search(demo["question"]).id)

        self.assertEqual(found.status, "done")
        self.assertEqual([(s.step, s.error_type) for s in store.list_steps(found.id) if s.status != "ok"], [])
        kept = store.list_candidates(found.id, kept_only=True, include_skipped=False)
        in_network = {p["name"] for p in serve.CAST["people"] if "network_days" in p}
        sections = {}
        for candidate in kept:
            sections.setdefault(candidate.section, []).append(candidate)
        expected = {"network": sum(n in in_network for n in demo["hits"]),
                    "new": sum(n not in in_network for n in demo["hits"])}
        self.assertEqual({k: len(v) for k, v in sections.items()}, expected)
        fit = next(s for s in store.list_steps(found.id) if s.step == "fit")
        verdicts = FitOut.model_validate_json(store.get_payload(fit.id)[1]).verdicts
        self.assertEqual({verdicts.get(c.person_id) for c in sections["new"]}, {"yes"})


if __name__ == "__main__":
    unittest.main()
