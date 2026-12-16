"""Exercise the release builder in a disposable copy of its inputs."""

import hashlib
import json
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SKILL = Path("skills/release-thread")
AGENT = SKILL / "agents/openai.yaml"
ZIP = Path("dist/release-thread-skill.zip")
SUMS = Path("dist/SHA256SUMS")


class BuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name).resolve()  # macOS temp dirs sit behind a symlink
        (self.work / "tools").mkdir()
        shutil.copyfile(ROOT / "tools/build.py", self.work / "tools/build.py")
        shutil.copyfile(ROOT / "product.json", self.work / "product.json")
        (self.work / "docs").mkdir()
        for name in ("docs/README.ar.md.in", "README.ar.md"):
            shutil.copyfile(ROOT / name, self.work / name)
        shutil.copytree(ROOT / SKILL, self.work / SKILL)

    def build(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(self.work / "tools/build.py"), *args],
            cwd=self.work, capture_output=True, timeout=20, check=False,
        )

    def assert_built(self, *args):
        result = self.build(*args)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_check_is_read_only(self):
        metadata = self.work / AGENT
        before = (metadata.read_bytes(), metadata.stat().st_mtime_ns)
        self.assert_built("--check")
        self.assertEqual((metadata.read_bytes(), metadata.stat().st_mtime_ns), before)
        self.assertFalse((self.work / "dist").exists())

    def test_source_limit_precedes_decode_and_publication(self):
        for name in (SKILL / "SKILL.md", Path("product.json")):
            with self.subTest(name=name):
                (self.work / name).write_bytes(b"\xff" * (1024 * 1024 + 1))
                result = self.build("--dist")
                self.assertEqual(result.returncode, 1)
                self.assertIn(b"source exceeds 1048576 bytes", result.stderr)
                self.assertIn(name.as_posix().encode(), result.stderr)
                self.assertFalse((self.work / "dist").exists())

    def test_failure_installing_checksum_restores_pair_or_empty_directory(self):
        build = runpy.run_path(str(self.work / "tools/build.py"))
        replace = os.replace

        def fail_checksum(src, dst):
            if Path(src).name == "SHA256SUMS" and dst == self.work / SUMS:
                raise OSError("checksum install failed")
            replace(src, dst)

        for previous in (False, True):
            if previous:
                self.assert_built("--dist")
            directory = self.work / "dist"
            directory.mkdir(exist_ok=True)
            expected = {p.name: p.read_bytes() for p in directory.iterdir()}
            with patch.object(os, "replace", side_effect=fail_checksum):
                with self.assertRaisesRegex(OSError, "checksum install failed"):
                    build["build_dist"]({"new": b"new contents"})
            self.assertEqual({p.name: p.read_bytes() for p in directory.iterdir()}, expected)

    def test_busy_publisher_is_left_alone(self):
        lock = self.work / "dist/.publishing"
        lock.mkdir(parents=True)
        (lock / "SHA256SUMS").write_bytes(b"busy")
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b".publishing", result.stderr)
        self.assertEqual((lock / "SHA256SUMS").read_bytes(), b"busy")
        self.assertFalse((self.work / ZIP).exists())

    def test_arabic_readme_regenerates_from_template(self):
        target = self.work / "README.ar.md"
        target.write_bytes(b"stale")
        self.assertEqual(self.build("--check").returncode, 1)
        self.assert_built()
        self.assertEqual(target.read_text(encoding="utf-8"),
                         (self.work / "docs/README.ar.md.in").read_text(encoding="utf-8"))
        self.assert_built("--check")

    def test_drift_fails_check_and_dist_until_regenerated(self):
        product = self.work / "product.json"
        data = json.loads(product.read_text(encoding="utf-8"))
        data["display_name"] = "Release Thread (local test)"
        product.write_text(json.dumps(data), encoding="utf-8")
        metadata = self.work / AGENT
        before = metadata.read_bytes()
        for flag in ("--check", "--dist"):
            with self.subTest(flag=flag):
                result = self.build(flag)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(b"agents/openai.yaml is stale", result.stderr)
                self.assertEqual(metadata.read_bytes(), before)
        self.assertFalse((self.work / "dist").exists())
        self.assert_built()
        self.assertIn(b'display_name: "Release Thread (local test)"', metadata.read_bytes())
        self.assert_built("--check")

    def test_missing_fixture_fails_check(self):
        (self.work / SKILL / "assets/demo/reviewed/reviews.csv").unlink()
        result = self.build("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"assets/demo/reviewed/reviews.csv", result.stderr)

    def test_deep_manifest_fails_with_one_line(self):
        (self.work / "product.json").write_bytes(b"[" * 10000 + b"]" * 10000)
        result = self.build("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertRegex(result.stderr, rb"\Abuild: [^\r\n]{1,200}\n\Z")

    @unittest.skipUnless(hasattr(os, "link"), "hard links required")
    def test_dist_rejects_hard_linked_source(self):
        relative = SKILL / "assets/demo/before/source.md"
        source = self.work / relative
        target = self.work / "separate.md"
        source.replace(target)
        try:
            os.link(target, source)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"hard link unavailable ({type(exc).__name__})")
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1, result.stderr)
        expected = f"build: hard-linked source file: {relative.as_posix()}\n"
        self.assertEqual(result.stderr, expected.encode("ascii"))
        self.assertFalse((self.work / "dist").exists())

    def test_zip_and_checksum_repeat_after_mtime_and_line_ending_changes(self):
        self.assert_built("--dist")
        archive = (self.work / ZIP).read_bytes()
        sums = (self.work / SUMS).read_bytes()
        expected = f"{hashlib.sha256(archive).hexdigest()}  {ZIP.name}\n"
        self.assertEqual(sums, expected.encode("ascii"))

        source = self.work / SKILL / "assets/demo/before/source.md"
        normalized = source.read_text(encoding="utf-8")
        source.write_bytes(normalized.replace("\n", "\r\n").encode("utf-8"))
        os.utime(source, (1700000000, 1700000000))
        self.assert_built("--dist")
        self.assertEqual((self.work / ZIP).read_bytes(), archive)
        self.assertEqual((self.work / SUMS).read_bytes(), sums)

    def test_exact_layout_excludes_workspace_files(self):
        (self.work / "README.md").write_text("outside the skill", encoding="utf-8")
        (self.work / SKILL / "local-notes.txt").write_text("unlisted", encoding="utf-8")
        expected = {
            "release-thread/SKILL.md",
            "release-thread/agents/openai.yaml",
            "release-thread/references/input-format.md",
            "release-thread/references/limits.md",
            "release-thread/scripts/release_thread.py",
        }
        for stage in ("before", "after", "reviewed"):
            for filename in ("records.csv", "links.csv", "reviews.csv", "source.md"):
                expected.add(f"release-thread/assets/demo/{stage}/{filename}")

        self.assert_built("--dist")
        with zipfile.ZipFile(self.work / ZIP) as bundle:
            self.assertEqual(bundle.namelist(), sorted(expected))
            for member in bundle.infolist():
                source = self.work / "skills" / member.filename
                self.assertEqual(bundle.read(member), source.read_text(encoding="utf-8").encode("utf-8"))
                self.assertEqual(member.date_time, (1980, 1, 1, 0, 0, 0))

    def test_extracted_bundle_runs_both_demo_stages(self):
        self.assert_built("--dist")
        installed = self.work / "installed"
        with zipfile.ZipFile(self.work / ZIP) as bundle:
            bundle.extractall(installed)
        script = installed / "release-thread/scripts/release_thread.py"
        for stage, exit_code in (("changed", 1), ("reviewed", 0)):
            with self.subTest(stage=stage):
                result = subprocess.run(
                    [sys.executable, "-I", str(script), "demo", "--stage", stage, "--format", "json"],
                    cwd=installed, capture_output=True, timeout=20, check=False,
                )
                self.assertEqual(result.returncode, exit_code, result.stderr)
                self.assertEqual(result.stderr, b"")
                report = json.loads(result.stdout)
                self.assertEqual([change["id"] for change in report["changes"]], ["R-EXPORT"])

    def make_symlink(self, path, target, *, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlink unavailable: {exc}")

    def test_dist_rejects_linked_source(self):
        source = self.work / SKILL / "assets/demo/before/source.md"
        target = self.work / "separate.md"
        source.replace(target)
        self.make_symlink(source, target)
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"unexpected file type", result.stderr)
        self.assertFalse((self.work / "dist").exists())

    def test_dist_rejects_linked_output_directory(self):
        target = self.work / "separate"
        target.mkdir()
        self.make_symlink(self.work / "dist", target, directory=True)
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"unexpected file type: dist", result.stderr)
        self.assertEqual(list(target.iterdir()), [])
