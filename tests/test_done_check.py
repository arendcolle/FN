import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Built from parts so this file does not match its own pattern.
PATTERN = re.compile("|".join([r"\bti" r"es\b", "tie" "_json", "tie" "_text", "GOLD" "_TIE", "HIT" "_LIMIT"]))
SKIPPED = (ROOT / "src" / "lionet" / "migrations",)


class DoneCheckTest(unittest.TestCase):
    def test_no_name_of_the_removed_label_is_left_in_src_or_tests(self):
        """No file git tracks under src/ or tests/ names the removed label, its step, column or limit; migrations are
        history, and untracked local recordings hold page text, not code."""
        found = []
        tracked = subprocess.run(["git", "ls-files", "src", "tests"], cwd=ROOT, capture_output=True, text=True, check=True)
        for path in sorted(ROOT / name for name in tracked.stdout.splitlines()):
            if not path.is_file() or any(path.is_relative_to(d) for d in SKIPPED):
                continue
            for number, line in enumerate(path.read_bytes().decode("utf-8", errors="replace").splitlines(), 1):
                if PATTERN.search(line):
                    found.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:120]}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
