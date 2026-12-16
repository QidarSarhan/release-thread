"""Check shipped synthetic examples and documentation against their sources."""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest

from test_input import rt


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "release-thread"
SCRIPT = SKILL / "scripts" / "release_thread.py"
DEMO = SKILL / "assets" / "demo"
TRANSCRIPT = ROOT / "docs" / "demo" / "release-thread-output.txt"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args], cwd=ROOT,
        capture_output=True, timeout=15, check=False,
    )


class FactsTests(unittest.TestCase):
    def test_demo_text_matches_documented_output(self):
        _, changed_and_reviewed = TRANSCRIPT.read_text(encoding="utf-8").split("$ demo\n", 1)
        changed, reviewed = changed_and_reviewed.split("\n$ demo --stage reviewed\n", 1)
        for flags, expected_exit, expected in (
            ((), 1, changed),
            (("--stage", "reviewed"), 0, reviewed),
        ):
            with self.subTest(flags=flags):
                result = cli("demo", *flags)
                self.assertEqual(result.returncode, expected_exit, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertEqual(result.stdout, expected.encode("utf-8"))

    def test_readme_summary_matches_changed_transcript(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        excerpt = readme.split("```text\n", 1)[1].split("```", 1)[0]
        changed = TRANSCRIPT.read_text(encoding="utf-8").split("\n$ demo --stage reviewed\n", 1)[0]
        self.assertTrue(changed.endswith("\n" + excerpt))
        arabic = (ROOT / "README.ar.md").read_text(encoding="utf-8")
        self.assertIn(excerpt, arabic)
        self.assertIn(readme.split("```sh\n", 1)[1].split("```", 1)[0], arabic)
        self.assertIn("رمز الخروج 1", arabic)
        self.assertIn("رمز الخروج 0", arabic)

    def test_changed_demo_finds_only_export_scope(self):
        result = cli("demo", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(
            [(row["id"], row["before_revision"], row["after_revision"]) for row in report["changes"]],
            [("R-EXPORT", "A", "B")],
        )
        self.assertEqual(
            [(row["id"], row["state"]) for row in report["findings"]],
            [(key, "review_required") for key in ("C-ACCESS", "M-EXPORT", "R-EXPORT", "T-EXPORT")],
        )
        claim = report["findings"][1]
        self.assertEqual(claim["link_path"], [["M-EXPORT", "A", "depends_on", "R-EXPORT", "A"]])
        self.assertEqual(
            [(s["side"], s["revision"], s["anchor"]) for s in claim["sources"] if s["id"] == "R-EXPORT"],
            [("before", "A", "export-rule"), ("after", "B", "export-rule")],
        )

    def test_reviewed_claim_cites_fresh_scope_and_qa(self):
        result = cli("demo", "--stage", "reviewed", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["summary"],
                         {"changes": 1, "review_required": 0, "reviewed": 4, "coverage_gaps": 1})
        claim = next(row for row in report["findings"] if row["id"] == "M-EXPORT")
        self.assertEqual((claim["state"], claim["after_revision"]), ("reviewed", "B"))
        self.assertEqual(
            {(s["id"], s["revision"], s["anchor"]) for s in claim["sources"] if s["side"] == "after"},
            {("M-EXPORT", "B", "export-claim"), ("R-EXPORT", "B", "export-rule"),
             ("T-EXPORT", "B", "export-check")},
        )

    def test_demo_retains_baseline_decisions_and_unchanged_control(self):
        before = rt.load_snapshot(DEMO, "before")
        for stage in ("after", "reviewed"):
            with self.subTest(stage=stage):
                snapshot = rt.load_snapshot(DEMO, stage)
                self.assertTrue(set(before.reviews).issubset(snapshot.reviews))
                for id_ in ("R-DATE", "T-DATE"):
                    self.assertEqual(snapshot.records[(id_, "A")], before.records[(id_, "A")])

    def test_manifest_script_count_matches_bundle(self):
        product = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))
        bundle_files = runpy.run_path(str(ROOT / "tools/build.py"))["BUNDLE_FILES"]
        scripts = [name for name in bundle_files if name.startswith("scripts/") and name.endswith(".py")]
        self.assertEqual(product["facts"]["scripts"]["value"], len(scripts))

    def test_version_matches_reports_and_docs(self):
        product = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))
        version = product["version"]
        result = cli("demo", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["schema_version"], version)
        self.assertIn(f'version: "{version}"', (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(f"## {version} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        contract = (SKILL / "references" / "input-format.md").read_text(encoding="utf-8")
        self.assertIn(f"Version {version}.", contract)

    def test_limits_document_runtime_constants(self):
        limits = (SKILL / "references" / "limits.md").read_text(encoding="utf-8")
        mib = 1024 * 1024
        for size in (rt.MAX_FILE_BYTES, rt.MAX_SNAPSHOT_BYTES):
            self.assertEqual(size % mib, 0)
        for prefix, limit in (
            ("One CSV or Markdown file", f"{rt.MAX_FILE_BYTES // mib} MiB"),
            ("All CSV and referenced Markdown files", f"{rt.MAX_SNAPSHOT_BYTES // mib} MiB"),
            ("CSV rows", f"{rt.MAX_ROWS:,} data rows"),
            ("CSV fields", f"{rt.MAX_FIELD_CHARS:,} characters"),
            ("Snapshot and source paths", f"{rt.MAX_PATH_COMPONENTS} slash-separated components"),
        ):
            with self.subTest(prefix=prefix):
                self.assertIn(f"| {prefix} | {limit}", limits)
