"""Snapshot contract tests with synthetic data."""

import csv
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "skills" / "release-thread" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import release_thread as rt  # noqa: E402


HEADERS = {
    "records": ("id", "revision", "kind", "owner", "source_path", "anchor", "sha256"),
    "links": ("from_id", "from_revision", "relation", "to_id", "to_revision", "state"),
    "reviews": ("id", "revision", "reviewer", "role", "decision", "basis_sha256"),
}
BODY = "Fictional caf\u00e9 export, with trailing space \n"
SHA = hashlib.sha256(BODY.encode("utf-8")).hexdigest()


def block(anchor, body=BODY):
    return (f"<!-- release-thread:begin {anchor} -->\n{body}"
            f"<!-- release-thread:end {anchor} -->")


class SnapshotFixture:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.snapshot = self.root / "snap"
        self.snapshot.mkdir()
        for table in HEADERS:
            self.write_table(table)
        self.write_source(block("rule") + "\n" + block("qa"))

    def write_table(self, table, *rows):
        with (self.snapshot / f"{table}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(HEADERS[table])
            writer.writerows(rows)

    def write_source(self, text):
        (self.snapshot / "source.md").write_bytes(text.encode("utf-8-sig"))

    def load(self):
        return rt.load_snapshot(self.root, "snap")

    def assert_error(self, code):
        with self.assertRaises(rt.InputError) as error:
            self.load()
        self.assertEqual(error.exception.code, code)
        return error.exception

    def record(self, **changes):
        return rt.Record("R", "A", "rule", "PM", "source.md", "rule", SHA)._replace(**changes)


class InputTests(SnapshotFixture, unittest.TestCase):
    def test_header_only_snapshot(self):
        self.assertEqual(self.load(), rt.Snapshot({}, (), ()))

    def test_exact_header_required(self):
        for content in (b"", b"id,revision\n", b"ID,revision,kind,owner,source_path,anchor,sha256\n",
                        b"id,revision,kind,owner,source_path,anchor,sha256,extra\n"):
            with self.subTest(content=content):
                (self.snapshot / "records.csv").write_bytes(content)
                with self.assertRaises(rt.InputError) as error:
                    self.load()
                self.assertIn(error.exception.code, {"invalid_header", "column_count"})

    def test_missing_and_extra_cells(self):
        record = self.record()
        for row in (record[:-1], (*record, "extra"), ()):
            with self.subTest(row=row):
                self.write_table("records", row)
                self.assert_error("column_count")

    def test_invalid_quoting(self):
        header = ",".join(HEADERS["records"]) + "\n"
        for row in ('R,A,rule,"open', 'R,A,rule,"closed"tail', 'R,A,rule,un"quoted'):
            with self.subTest(row=row):
                (self.snapshot / "records.csv").write_text(header + row, encoding="utf-8")
                self.assert_error("malformed_csv")

    def test_utf8_bom_quoted_fields_and_line_endings(self):
        self.write_source(block("rule").replace("\n", "\r\n"))
        record = self.record(owner='  QA, "caf\u00e9"\r\nsecond\rthird  ')
        self.write_table("records", record)
        self.assertEqual(self.load().records[record.key].owner,
                         '  QA, "caf\u00e9"\nsecond\nthird  ')

    def test_final_row_without_newline(self):
        record = self.record()
        self.write_table("records", record)
        path = self.snapshot / "records.csv"
        path.write_bytes(path.read_bytes().removesuffix(b"\r\n"))
        self.assertEqual(self.load().records[record.key], record)

    def test_invalid_utf8_in_table_and_source(self):
        path = self.snapshot / "records.csv"
        path.write_bytes(b"\xff")
        self.assert_error("invalid_utf8")
        self.write_table("records", self.record())
        (self.snapshot / "source.md").write_bytes(b"\xff")
        self.assert_error("invalid_utf8")

    def test_duplicate_id_with_different_revision(self):
        self.write_table("records", self.record(), self.record(revision="B"))
        self.assert_error("duplicate_id")

    def test_invalid_record_values(self):
        for fields in ({"kind": "story"}, {"id": "bad id"}, {"anchor": "-bad"}, {"owner": " \t"},
                       {"revision": ""}, {"sha256": SHA.upper()}):
            with self.subTest(fields=fields):
                self.write_table("records", self.record(**fields))
                self.assert_error("invalid_record")

    def test_source_digest_walks_lf_only_and_accepts_empty_block(self):
        body = "line\u2028separator\n"
        self.write_source(block("rule", body).replace("\n", "\r") + "\r" + block("empty", ""))
        record = self.record(sha256=hashlib.sha256(body.encode("utf-8")).hexdigest())
        empty = self.record(id="EMPTY", anchor="empty", sha256=hashlib.sha256(b"").hexdigest())
        self.write_table("records", record, empty)
        self.assertEqual(self.load().records, {record.key: record, empty.key: empty})

    def test_source_drift_and_missing_anchor(self):
        self.write_table("records", self.record())
        self.write_source(block("rule", "changed\n"))
        self.assert_error("source_drift")
        self.write_source(block("different"))
        self.assert_error("missing_anchor")

    def test_duplicate_anchor(self):
        self.write_table("records", self.record())
        self.write_source(block("rule") + "\n" + block("rule"))
        self.assert_error("duplicate_anchor")

    def test_invalid_source_markers(self):
        self.write_table("records", self.record())
        for text in (block("rule").replace("end rule", "end qa"),
                     "<!-- release-thread:begin rule -->\n" + block("qa"),
                     "<!-- release-thread:begin rule -->",
                     block("rule") + "\n<!-- release-thread:end qa -->",
                     block("rule").replace("begin rule", "begin  rule")):
            with self.subTest(text=text):
                self.write_source(text)
                self.assert_error("source_markers")

    def test_link_keys_and_historical_target(self):
        self.write_table("records", self.record(), self.record(id="T", kind="qa", anchor="qa"))
        current = ("T", "A", "verifies", "R", "A", "approved")
        historical = ("T", "A", "verifies", "R", "OLD", "draft")
        self.write_table("links", current, historical)
        self.assertEqual(self.load().links, (rt.Link(*current), rt.Link(*historical)))
        self.write_table("links", current, (*current[:-1], "draft"))
        self.assert_error("duplicate_link")

    def test_invalid_link_endpoints_and_values(self):
        self.write_table("records", self.record(), self.record(id="T", kind="qa", anchor="qa"))
        for link, code in (
            (("T", "A", "verifies", "T", "A", "approved"), "link_kind"),
            (("R", "A", "verifies", "R", "OLD", "approved"), "link_kind"),
            (("T", "B", "verifies", "R", "A", "approved"), "missing_link_source"),
            (("T", "A", "checks", "R", "A", "draft"), "invalid_link"),
            (("T", "A", "verifies", "R", "A", "accepted"), "invalid_link"),
        ):
            with self.subTest(link=link):
                self.write_table("links", link)
                self.assert_error(code)

    def test_historical_review_rows_preserved(self):
        row = ("OLD", "B", " Reviewer ", "product", "retire", SHA)
        self.write_table("reviews", row, row)
        self.assertEqual(self.load().reviews, (rt.Review(*row), rt.Review(*row)))

    def test_invalid_review_values(self):
        for row in (("R", "A", " ", "qa", "accept", SHA),
                    ("R", "A", "QA", "engineering", "accept", SHA),
                    ("R", "A", "QA", "qa", "approved", SHA),
                    ("R", "A", "QA", "qa", "hold", "bad")):
            with self.subTest(row=row):
                self.write_table("reviews", row)
                self.assert_error("invalid_review")
