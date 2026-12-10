"""Unit tests for src/harness/export_artifact.py."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import export_artifact as ea  # noqa: E402


class TestExportArtifact(unittest.TestCase):
    def test_excludes_sensitive_files_and_detects_leaks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_repo = root / "repo"
            out_dir = root / "artifact"
            (src_repo / ".git").mkdir(parents=True)
            (src_repo / ".git" / "config").write_text("url = https://github.com/PASS-IITG/secret")
            (src_repo / "CLAUDE.md").write_text("Prabhnoor and Niket")
            (src_repo / "AGENTS.md").write_text("Janhvi")
            (src_repo / "src").mkdir()
            (src_repo / "src" / "clean.py").write_text("print('ok')\n")
            (src_repo / "src" / "leaky.py").write_text("PATH = '/Users/honey0025/fuzzwork'\n# by Niket\n")

            copied = ea.export_tree(src_repo, out_dir, include_paths=["src"], redact=False)
            self.assertEqual(copied, ["src/clean.py", "src/leaky.py"])
            self.assertFalse((out_dir / ".git").exists())
            self.assertFalse((out_dir / "CLAUDE.md").exists())
            self.assertFalse((out_dir / "AGENTS.md").exists())

            leaks = ea.scan_for_leaks(out_dir)
            kinds = {x["kind"] for x in leaks}
            self.assertIn("home_path", kinds)
            self.assertIn("author_or_handle", kinds)

    def test_redact_strips_home_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_repo = root / "repo"
            out_dir = root / "artifact"
            (src_repo / "src").mkdir(parents=True)
            (src_repo / "src" / "cfg.py").write_text(
                "P = '/Users/honey0025/work'\nU = 'https://github.com/PASS-IITG/repo'\n"
            )
            ea.export_tree(src_repo, out_dir, include_paths=["src"], redact=True)
            leaks = ea.scan_for_leaks(out_dir)
            self.assertEqual(leaks, [])


if __name__ == "__main__":
    unittest.main()
