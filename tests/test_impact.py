"""Impact analysis tests for synthetic release snapshots."""

import unittest
from unittest.mock import patch

from test_input import SHA, rt


def record(id_, revision="A", kind="rule", owner="Product", digest=SHA):
    return rt.Record(id_, revision, kind, owner, "source.md", id_, digest)


def link(source, target, relation="depends_on", state="approved"):
    return rt.Link(*source.key, relation, *target.key, state)


def snapshot(*records, links=()):
    return rt.Snapshot({item.key: item for item in records}, tuple(links), ())


class ImpactTests(unittest.TestCase):
    def test_chain_refused_before_expanding_shared_paths(self):
        rules = [record(str(i)) for i in range(400)]
        edges = [link(a, b) for a, b in zip(rules, rules[1:])]
        before = snapshot(*rules, links=edges)
        after = snapshot(*rules[:-1])
        with patch.object(rt, "_finding", side_effect=AssertionError("expanded path")):
            with self.assertRaisesRegex(rt.InputError, "report_limit"):
                rt.compare_snapshots(before, after)

    def test_render_limit_counts_encoded_bytes_in_every_format(self):
        report = rt.compare_snapshots(snapshot(), snapshot(record("R", owner="م" * 20)))
        for fmt in ("json", "text", "markdown"):
            expected = rt.render_report(report, fmt)
            size = len(expected.encode("utf-8"))
            with patch.object(rt, "MAX_REPORT_BYTES", size):
                self.assertEqual(rt.render_report(report, fmt), expected)
            with patch.object(rt, "MAX_REPORT_BYTES", size - 1):
                with self.assertRaisesRegex(rt.InputError, "report_limit"):
                    rt.render_report(report, fmt)

    def test_rule_addition_and_removal(self):
        removed = record("R-OLD")
        added = record("R-NEW")
        report = rt.compare_snapshots(snapshot(removed), snapshot(added))
        self.assertEqual(report["changes"], [
            {"id": "R-NEW", "type": "added", "before_revision": None,
             "after_revision": "A", "before_sha256": None, "after_sha256": SHA},
            {"id": "R-OLD", "type": "removed", "before_revision": "A",
             "after_revision": None, "before_sha256": SHA, "after_sha256": None},
        ])
        self.assertEqual([item["link_path"] for item in report["findings"]], [[], []])
        self.assertEqual(report["summary"], {
            "changes": 2, "review_required": 2, "reviewed": 0, "coverage_gaps": 2,
        })

    def test_revision_change_preserves_deleted_baseline_link_and_excludes_control(self):
        rule = record("R-EXPORT")
        current = record("R-EXPORT", "B", digest="b" * 64)
        old_qa = record("T-EXPORT", kind="qa", owner="QA")
        new_qa = record("T-EXPORT", "B", "qa", "Pilot QA")
        dates = record("R-DATE")
        date_control = record("C-DATE", kind="control", owner="Security")
        old_edge = link(old_qa, rule, "verifies")
        unrelated_edge = link(date_control, dates, "controls")
        before = snapshot(rule, old_qa, dates, date_control, links=[old_edge, unrelated_edge])
        after = snapshot(current, new_qa, dates, date_control, links=[unrelated_edge])
        report = rt.compare_snapshots(before, after)
        self.assertEqual([item["id"] for item in report["findings"]], ["R-EXPORT", "T-EXPORT"])
        self.assertEqual(report["changes"][0]["after_sha256"], "b" * 64)
        self.assertEqual(report["coverage_gaps"], [])
        finding = report["findings"][1]
        self.assertEqual(finding["owner"], "Pilot QA")
        self.assertEqual(finding["link_path"], [old_edge.key])
        self.assertEqual(
            [(item["side"], item["id"], item["revision"]) for item in finding["sources"]],
            [("before", "R-EXPORT", "A"), ("before", "T-EXPORT", "A"),
             ("after", "R-EXPORT", "B"), ("after", "T-EXPORT", "B")],
        )

    def test_revision_reuse_rejects_digest_or_other_record_changes(self):
        rule = record("R")
        for update in (rule._replace(sha256="a" * 64), rule._replace(owner="QA")):
            with self.subTest(update=update), self.assertRaisesRegex(rt.InputError, "revision_reused"):
                rt.compare_snapshots(snapshot(rule), snapshot(update))

    def test_historical_target_for_removed_or_superseded_rule(self):
        rule = record("R")
        claim = record("M", kind="claim")
        edge = link(claim, rule)
        before = snapshot(rule, claim)
        for records in ((claim,), (claim, rule._replace(revision="B"))):
            with self.subTest(records=records):
                report = rt.compare_snapshots(before, snapshot(*records, links=[edge]))
                self.assertEqual(report["findings"][0]["link_path"], [edge.key])
                self.assertEqual(report["coverage_gaps"], [
                    {"code": "stale_target", "id": "M", "revision": "A", "edge": edge.key},
                ])

    def test_stale_nonrule_target_drives_transitive_impact(self):
        evidence = record("E", kind="evidence")
        rule = record("R")
        qa = record("T", kind="qa")
        historical = link(rule, evidence, "supported_by")
        verifies = link(qa, rule, "verifies")
        after = snapshot(rule, qa, links=[historical, verifies])
        report = rt.compare_snapshots(snapshot(evidence, rule, qa), after)
        self.assertEqual(report["changes"], [])
        self.assertEqual([item["id"] for item in report["findings"]], ["R", "T"])
        self.assertEqual(report["findings"][1]["link_path"], [verifies.key, historical.key])

    def test_wrong_historical_endpoint_kind(self):
        rule = record("R")
        claim = record("M", kind="claim")
        after = snapshot(claim, links=[link(claim, rule, "substantiated_by")])
        with self.assertRaisesRegex(rt.InputError, "link_kind"):
            rt.compare_snapshots(snapshot(rule), after)

    def test_unknown_targets_fail_comparison_for_either_side_and_link_state(self):
        rule = record("R")
        for state in ("approved", "draft"):
            item = snapshot(rule, links=[link(rule, record("MISSING"), state=state)])
            for before, after in ((item, snapshot()), (snapshot(), item)):
                with self.subTest(state=state, before=before), self.assertRaisesRegex(
                        rt.InputError, "missing_link_target"):
                    rt.compare_snapshots(before, after)

    def test_baseline_cannot_point_forward(self):
        added = record("R")
        qa = record("T", kind="qa")
        before = snapshot(qa, links=[link(qa, added, "verifies")])
        with self.assertRaisesRegex(rt.InputError, "missing_link_target"):
            rt.compare_snapshots(before, snapshot(qa, added))

    def test_standalone_validation_reports_draft_and_unresolved(self):
        qa = record("T", kind="qa")
        edge = link(qa, record("R"), "verifies", "draft")
        report = rt.validate_snapshot(snapshot(qa, links=[edge]))
        self.assertEqual([gap["code"] for gap in report["coverage_gaps"]],
                         ["draft_link", "unresolved_target"])
        self.assertEqual(report["changes"], [])
        self.assertEqual(report["findings"], [])

    def test_local_draft_is_a_deduplicated_gap_without_impact(self):
        rule = record("R")
        updated = rule._replace(revision="B")
        qa = record("T", kind="qa")
        draft = link(qa, rule, "verifies", "draft")
        before = snapshot(rule, qa, links=[draft])
        report = rt.compare_snapshots(before, snapshot(updated, qa, links=[draft]))
        self.assertEqual([item["id"] for item in report["findings"]], ["R"])
        self.assertEqual([gap["code"] for gap in report["coverage_gaps"]],
                         ["draft_link", "no_approved_dependents", "unresolved_target"])

    def test_diamond_and_multiple_roots_use_lexical_order_in_report_direction(self):
        rule_a, rule_b = record("R-A"), record("R-B")
        qa_a, qa_b = record("T-A", kind="qa"), record("T-B", kind="qa")
        claim = record("M", kind="claim")
        via_a = link(claim, qa_a, "substantiated_by")
        via_b = link(claim, qa_b, "substantiated_by")
        a_to_b = link(qa_a, rule_b, "verifies")
        b_to_a = link(qa_b, rule_a, "verifies")
        b_to_b = link(qa_b, rule_b, "verifies")
        records = (rule_a, rule_b, qa_a, qa_b, claim)
        edges = [via_b, b_to_a, via_a, a_to_b, b_to_b]
        report = rt.compare_snapshots(snapshot(), snapshot(*records, links=edges))
        self.assertEqual(report["findings"][0]["link_path"], [via_a.key, a_to_b.key])
        self.assertEqual(report, rt.compare_snapshots(
            snapshot(), snapshot(*reversed(records), links=reversed(edges))))
        direct = link(claim, rule_a)
        report = rt.compare_snapshots(snapshot(), snapshot(*records, links=[*edges, direct]))
        self.assertEqual(report["findings"][0]["link_path"], [direct.key])

    def test_per_snapshot_cycles_include_self_loops(self):
        first, second = record("R-1"), record("R-2")
        for edges in ([link(first, first)], [link(first, second), link(second, first)]):
            cyclic = snapshot(first, second, links=edges)
            for before, after in ((cyclic, snapshot()), (snapshot(), cyclic)):
                with self.subTest(edges=edges, before=before), self.assertRaisesRegex(
                        rt.InputError, "approved_cycle"):
                    rt.compare_snapshots(before, after)

    def test_cycle_in_union_terminates_and_reports_impact(self):
        first, second, removed = record("R-1"), record("R-2"), record("R-OLD")
        toward_root = link(first, removed)
        toward_first = link(second, first)
        before = snapshot(first, second, removed, links=[toward_root, toward_first])
        after = snapshot(first, second, links=[link(first, second)])
        report = rt.compare_snapshots(before, after)
        self.assertEqual([item["id"] for item in report["findings"]], ["R-1", "R-2", "R-OLD"])
        self.assertEqual(report["findings"][1]["link_path"], [toward_first.key, toward_root.key])

    def test_no_rule_changes_or_gaps(self):
        rule = record("R")
        qa = record("QA", kind="qa")
        before = snapshot(rule, qa, links=[link(qa, rule, "verifies")])
        self.assertEqual(rt.compare_snapshots(before, before)["summary"], {
            "changes": 0, "review_required": 0, "reviewed": 0, "coverage_gaps": 0,
        })


    def test_revision_change_without_digest_change_is_reported(self):
        rule = record("R")
        after = snapshot(rule._replace(revision="B"))
        report = rt.compare_snapshots(snapshot(rule), after)
        change, = report["changes"]
        self.assertEqual((change["type"], change["before_revision"], change["after_revision"]),
                         ("modified", "A", "B"))
        self.assertEqual(change["before_sha256"], change["after_sha256"])
        self.assertEqual(report["coverage_gaps"], [
            {"code": "no_approved_dependents", "id": "R", "revision": "B", "edge": None},
        ])
