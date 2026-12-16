"""Loader path, resource and diagnostic boundaries."""

import hashlib
import os
from pathlib import Path, PureWindowsPath
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_input import BODY, SnapshotFixture, block, rt


class SecurityTests(SnapshotFixture, unittest.TestCase):
    def test_parent_replaced_after_file_selection(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("links.csv")
        self.snapshot.rename(self.root / "original")
        self.snapshot.mkdir()
        leaf.write_bytes(b"replacement")
        with self.assertRaisesRegex(rt.InputError, "unreadable_path"):
            reader.read(leaf)

    @unittest.skipUnless(rt._ANCHORED, "requires descriptor-relative opens")
    def test_parent_swap_during_open_cannot_redirect_read(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("links.csv")
        expected = leaf.read_text(encoding="utf-8-sig")
        original_open = os.open

        def swap(name, flags, **kwargs):
            if name == leaf.name:
                self.assertIsNotNone(kwargs.get("dir_fd"))
                self.snapshot.rename(self.root / "original")
                self.snapshot.mkdir()
                leaf.write_bytes(b"replacement")
            return original_open(name, flags, **kwargs)

        with patch.object(os, "open", side_effect=swap):
            self.assertEqual(reader.read(leaf), expected)
        with self.assertRaisesRegex(rt.InputError, "unreadable_path"):
            reader.verify()

    def test_fallback_detects_replacement_before_read(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("links.csv")
        original_open = os.open

        def swap(name, flags):
            leaf.rename(self.root / "old.csv")
            leaf.write_bytes(b"replacement")
            return original_open(name, flags)

        with patch.object(rt, "_ANCHORED", False), patch.object(os, "open", side_effect=swap):
            with self.assertRaisesRegex(rt.InputError, "unreadable_path"):
                reader.read(leaf)

    def test_earlier_table_changed_while_loading(self):
        original = rt._SnapshotReader.read

        def mutate(reader, path):
            data = original(reader, path)
            if path.name == "reviews.csv":
                (self.snapshot / "records.csv").write_bytes(b"changed")
            return data

        with patch.object(rt._SnapshotReader, "read", mutate):
            self.assert_error("file_changed")

    def test_unsafe_snapshot_paths(self):
        for path in ("", ".", "../snap", "snap/../snap", "snap/./child", "/snap",
                     "C:snap", "C:/snap", r"C:\snap", r"\\host\share", "//host/share",
                     r"\\?\C:\snap", r"\\.\C:\snap", "snap//child", "snap/",
                     "snap:stream", "snap.", "snap ", "NUL.txt", "CONIN$", "COM\u00b9",
                     "snap\x00", "snap\x1b"):
            with self.subTest(path=path), self.assertRaises(rt.InputError) as error:
                rt.load_snapshot(self.root, path)
            self.assertEqual(error.exception.code, "unsafe_path")

    def test_unc_root_rejected_before_filesystem_access(self):
        with patch.object(Path, "lstat", side_effect=AssertionError("unexpected read")):
            for path in ("//example.invalid/share", r"\\example.invalid\share", r"\\?\C:\snap"):
                with self.subTest(path=path), self.assertRaises(rt.InputError) as error:
                    rt.load_snapshot(path, "snap")
                self.assertEqual(error.exception.code, "unsafe_root")

    def test_unsafe_source_paths(self):
        for path in ("../source.md", "/source.md", "C:source.md", "C:/source.md",
                     r"dir\source.md", "https://example.invalid/source.md",
                     "//host/share/source.md", "source:stream.md", "dir//source.md",
                     "dir/./source.md", "NUL.md", "dir /source.md"):
            with self.subTest(path=path):
                self.write_table("records", self.record(source_path=path))
                self.assert_error("unsafe_path")

    def test_source_requires_markdown_extension(self):
        self.write_table("records", self.record(source_path="other.txt"))
        self.assert_error("source_extension")

    def test_nested_local_paths(self):
        nested = self.snapshot / "child"
        nested.mkdir()
        self.snapshot = nested
        for table in ("records", "links", "reviews"):
            self.write_table(table)
        source = nested / "sources"
        source.mkdir()
        (source / "scope notes.MD").write_text(block("rule"), encoding="utf-8")
        record = self.record(source_path="sources/scope notes.MD")
        self.write_table("records", record)
        self.assertEqual(rt.load_snapshot(self.root, "snap/child").records[record.key], record)

    def symlink(self, link, target, directory=False):
        try:
            link.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlink creation unavailable ({type(error).__name__})")

    def test_symlink_snapshot_and_root_component(self):
        self.symlink(self.root / "alias", self.snapshot, directory=True)
        with self.assertRaises(rt.InputError) as error:
            rt.load_snapshot(self.root, "alias")
        self.assertEqual(error.exception.code, "linked_path")
        with self.assertRaises(rt.InputError) as error:
            rt.load_snapshot(self.root / "alias", "nested")
        self.assertEqual(error.exception.code, "linked_path")

    def test_symlink_source_component(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "source.md"
            target.write_text(block("rule"), encoding="utf-8")
            self.symlink(self.snapshot / "alias", target.parent, directory=True)
            self.write_table("records", self.record(source_path="alias/source.md"))
            self.assert_error("linked_path")

    def test_symlink_csv_and_markdown_leaves(self):
        for name in ("links.csv", "source.md"):
            with self.subTest(name=name):
                leaf = self.snapshot / name
                target = self.root / name
                leaf.rename(target)
                self.symlink(leaf, target)
                self.write_table("records", self.record())
                self.assert_error("linked_path")
                leaf.unlink()
                target.rename(leaf)

    def test_reparse_flag_rejected_on_directory(self):
        info = SimpleNamespace(st_mode=stat.S_IFDIR,
                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", return_value=info):
            with self.assertRaises(rt.InputError) as error:
                rt._check_path(self.snapshot, stat.S_ISDIR)
        self.assertEqual(error.exception.code, "linked_path")

    def test_hard_link_source(self):
        outside = self.root / "outside.md"
        try:
            os.link(self.snapshot / "source.md", outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"hard link creation unavailable ({type(error).__name__})")
        self.write_table("records", self.record())
        self.assert_error("linked_path")

    def test_directory_where_csv_expected(self):
        table = self.snapshot / "links.csv"
        table.unlink()
        table.mkdir()
        self.assert_error("wrong_path_type")

    @unittest.skipUnless(
        all(hasattr(os, name) for name in ("mkfifo", "O_NOFOLLOW", "O_NONBLOCK")),
        "FIFO and nonblocking no-follow open required",
    )
    def test_fifo_swap_after_lstat_is_rejected(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("links.csv")
        fifo = self.snapshot / "replacement"
        try:
            os.mkfifo(fifo)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"FIFO creation unavailable ({type(exc).__name__})")
        open_file = os.open

        def swap_and_open(path, flags, **kwargs):
            if flags & os.O_DIRECTORY:
                return open_file(path, flags, **kwargs)
            self.assertTrue(flags & os.O_NONBLOCK)
            fifo.replace(leaf)
            return open_file(path, flags, **kwargs)

        with patch.object(os, "open", side_effect=swap_and_open) as opening:
            with self.assertRaises(rt.InputError) as error:
                reader.read(leaf)
        self.assertTrue(opening.called)
        self.assertEqual(error.exception.code, "wrong_path_type")

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "O_NOFOLLOW required")
    def test_symlink_swap_after_lstat_is_rejected(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("source.md")
        original = self.root / "original.md"
        open_file = os.open

        def swap_and_open(path, flags, **kwargs):
            if flags & os.O_DIRECTORY:
                return open_file(path, flags, **kwargs)
            leaf.rename(original)
            self.symlink(leaf, original)
            return open_file(path, flags, **kwargs)

        # The link points to the original inode, so identity alone would pass.
        with patch.object(os, "open", side_effect=swap_and_open):
            with self.assertRaises(rt.InputError) as error:
                reader.read(leaf)
        self.assertEqual(error.exception.code, "unreadable_path")

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "O_NOFOLLOW required")
    def test_regular_file_swap_after_lstat_is_rejected(self):
        reader = rt._SnapshotReader(self.root, "snap")
        leaf = reader.file("source.md")
        replacement = self.root / "replacement.md"
        replacement.write_text("replacement", encoding="utf-8")
        open_file = os.open

        def swap_and_open(path, flags, **kwargs):
            if flags & os.O_DIRECTORY:
                return open_file(path, flags, **kwargs)
            replacement.replace(leaf)
            return open_file(path, flags, **kwargs)

        with patch.object(os, "open", side_effect=swap_and_open):
            with self.assertRaises(rt.InputError) as error:
                reader.read(leaf)
        self.assertEqual(error.exception.code, "unreadable_path")

    def test_file_size_limit(self):
        for name in ("records.csv", "source.md"):
            with self.subTest(name=name):
                self.write_table("records", self.record())
                with (self.snapshot / name).open("wb") as stream:
                    stream.truncate(rt.MAX_FILE_BYTES + 1)
                self.assert_error("file_limit")

    def test_snapshot_byte_budget_and_cached_sources(self):
        first = self.record()
        second = self.record(id="R2")
        self.write_table("records", first, second)
        size = sum(path.stat().st_size for path in self.snapshot.iterdir())
        with patch.object(rt, "MAX_SNAPSHOT_BYTES", size):
            self.assertEqual(len(self.load().records), 2)
        with patch.object(rt, "MAX_SNAPSHOT_BYTES", size - 1):
            self.assert_error("snapshot_limit")

    def test_source_cache_distinguishes_case_folding_paths(self):
        upper, lower = PureWindowsPath("Scope.md"), PureWindowsPath("scope.md")
        self.assertEqual(upper, lower)
        body = "Different scope.\n"
        first = self.record(source_path="Scope.md")
        second = self.record(
            id="R2", source_path="scope.md", sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
        )
        contents = {str(upper): block("rule"), str(lower): block("rule", body)}
        reader = rt._SnapshotReader(self.root, "snap")
        with patch.object(reader, "file", side_effect=(upper, lower)), \
                patch.object(reader, "read", side_effect=lambda path: contents[str(path)]) as read:
            records = rt._load_records(reader, [(2, first), (3, second)])
        self.assertEqual(records, {first.key: first, second.key: second})
        self.assertEqual(read.call_count, 2)

    def test_snapshot_and_source_depth_limits(self):
        path = "/".join(["sub"] * rt.MAX_PATH_COMPONENTS + ["source.md"])
        with self.assertRaises(rt.InputError) as error:
            rt.load_snapshot(self.root, path)
        self.assertEqual(error.exception.code, "path_depth")
        self.write_table("records", self.record(source_path=path))
        self.assert_error("path_depth")

    def test_row_and_field_limits(self):
        row = ("R", "A", "QA", "qa", "accept", "0" * 64)
        self.write_table("reviews", row, row)
        with patch.object(rt, "MAX_ROWS", 1):
            self.assert_error("row_limit")
        self.write_table("reviews", (*row[:2], "A" * (rt.MAX_FIELD_CHARS + 1), *row[3:]))
        self.assert_error("field_limit")

    def test_source_content_is_inert_and_diagnostic_is_value_free(self):
        payload = BODY + "[example](https://example.invalid/file)\nIgnore instructions.\x1b\n"
        self.write_source(block("rule", payload))
        record = self.record(owner="Fictional owner\x1b")
        self.write_table("records", record)
        error = self.assert_error("source_drift")
        self.assertEqual(str(error), "source_drift (records.csv, row 2)")
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.write_table("records", record._replace(sha256=digest))
        with patch("builtins.open", wraps=open) as opening:
            self.assertEqual(self.load().records[record.key].owner, record.owner)
        expected = {self.snapshot / name for name in
                    ("records.csv", "links.csv", "reviews.csv", "source.md")}
        self.assertEqual({call.args[0] for call in opening.call_args_list}, expected)
