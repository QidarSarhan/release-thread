"""Review decisions for synthetic release snapshots."""

import hashlib
import json
import unittest

from test_impact import link, record, snapshot
from test_input import rt


def digest(payload):
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def acceptance(subject, dependencies=(), edges=(), role="product"):
    basis = digest(["release-thread/review/v1", subject, sorted(dependencies),
                    sorted(edge.key for edge in edges)])
    return rt.Review(*subject.key, "Fixture reviewer", role, "accept", basis)


def retirement(subject, before, after, role="product"):
    graphs = [[sorted(side.records.values()),
               sorted(edge.key for edge in side.links if edge.state == "approved")]
              for side in (before, after)]
    basis = digest(["release-thread/retire/v1", subject, *graphs])
    return rt.Review(*subject.key, "Fixture reviewer", role, "retire", basis)


def compare(before, after, *decisions):
    return rt.compare_snapshots(before, after._replace(reviews=decisions))


def states(report):
    return {item["id"]: item["state"] for item in report["findings"]}


class ReviewTests(unittest.TestCase):
    def test_current_acceptance_updates_finding_and_summary(self):
        rule = record("R", owner='R\u00e9vision\t"\\\x01')
        decision = acceptance(rule)
        report = compare(snapshot(), snapshot(rule), decision, decision)
        self.assertEqual(states(report), {"R": "reviewed"})
        self.assertEqual(report["findings"][0]["next_action"], "")
        self.assertEqual(report["summary"], {
            "changes": 1, "review_required": 0, "reviewed": 1, "coverage_gaps": 1,
        })

    def test_wrong_role_decision_and_historical_key_are_inert(self):
        rule = record("R", "B")
        decision = acceptance(rule)
        for row in (decision._replace(role="qa"), decision._replace(decision="retire"),
                    decision._replace(revision="A"), decision._replace(id="R-HISTORY")):
            with self.subTest(row=row):
                self.assertEqual(states(compare(snapshot(), snapshot(rule), row)),
                                 {"R": "review_required"})

    def test_matching_hold_overrides_only_for_responsible_role_and_basis(self):
        rule = record("R")
        decision = acceptance(rule)
        hold = decision._replace(decision="hold", reviewer="Second reviewer")
        for row, expected in ((hold, "review_required"),
                              (hold._replace(role="qa"), "reviewed"),
                              (hold._replace(basis_sha256="0" * 64), "reviewed")):
            with self.subTest(row=row):
                self.assertEqual(states(compare(snapshot(), snapshot(rule), row, decision)),
                                 {"R": expected})

    def test_transitive_diamond_basis_deduplicates_records_and_keeps_all_edges(self):
        leaf = record("R-LEAF")
        left, right = record("R-L"), record("R-R")
        qa = record("T", kind="qa")
        edges = (link(qa, right, "verifies"), link(right, leaf),
                 link(qa, left, "verifies"), link(left, leaf))
        draft = link(right, left, state="draft")
        before = snapshot(left, right, qa, links=edges[:1] + edges[2:3])
        after = snapshot(right, qa, leaf, left, links=(*reversed(edges), draft))
        current = acceptance(qa, (leaf, left, right), edges, role="qa")
        incomplete = acceptance(qa, (leaf, left, right), edges[:-1], role="qa")
        self.assertEqual(states(compare(before, after, incomplete))["T"], "review_required")
        self.assertEqual(states(compare(before, after, current))["T"], "reviewed")

    def test_transitive_revision_and_digest_change_stales_carried_decision(self):
        leaf = record("R-LEAF")
        revised = record("R-LEAF", "B", digest="b" * 64)
        rule = record("R")
        qa = record("T", kind="qa")
        direct = link(qa, rule, "verifies")
        old_edges = (direct, link(rule, leaf))
        new_edges = (direct, link(rule, revised))
        old = acceptance(qa, (rule, leaf), old_edges, role="qa")
        current = acceptance(qa, (rule, revised), new_edges, role="qa")
        before = snapshot(leaf, rule, qa, links=old_edges)._replace(reviews=(old,))
        after = snapshot(revised, rule, qa, links=new_edges)
        self.assertEqual(states(compare(before, after, old))["T"], "review_required")
        self.assertEqual(states(compare(before, after, old, current))["T"], "reviewed")

    def test_historical_approved_target_prevents_even_an_exact_graph_hash(self):
        rule, revised = record("R"), record("R", "B")
        qa = record("T", kind="qa")
        stale = link(qa, rule, "verifies")
        before = snapshot(rule, qa)
        after = snapshot(revised, qa, links=(stale,))
        for row in (acceptance(qa, role="qa"), acceptance(qa, (rule,), (stale,), role="qa")):
            with self.subTest(row=row):
                report = compare(before, after, row)
                self.assertEqual(states(report)["T"], "review_required")
                self.assertIn("stale_target", [gap["code"] for gap in report["coverage_gaps"]])

    def test_retirement_requires_current_after_decision_and_respects_hold(self):
        rule = record("R")
        before, after = snapshot(rule), snapshot()
        row = retirement(rule, before, after)
        historical = before._replace(reviews=(row,))
        hold = row._replace(decision="hold")
        for rows, expected in (((), "review_required"), ((row,), "reviewed"),
                               ((row, hold), "review_required"),
                               ((row._replace(role="qa"),), "review_required"),
                               ((row._replace(decision="accept"),), "review_required")):
            with self.subTest(rows=rows):
                self.assertEqual(states(compare(historical, after, *rows))["R"], expected)

    def test_retirement_binds_both_graphs_and_ignores_draft_edges(self):
        rule = record("R")
        other = record("R-OTHER")
        qa = record("T", kind="qa")
        edge = link(qa, other, "verifies")
        before, after = snapshot(rule, other, qa), snapshot(other, qa)
        row = retirement(rule, before, after)
        for old, new in ((before._replace(links=(edge,)), after),
                         (before, after._replace(links=(edge,)))):
            with self.subTest(old=old, new=new):
                self.assertEqual(states(compare(old, new, row))["R"], "review_required")
        draft = after._replace(links=(edge._replace(state="draft"),))
        self.assertEqual(states(compare(before, draft, row))["R"], "reviewed")

    def test_removed_dependent_uses_historical_role_and_revision(self):
        rule, revised = record("R"), record("R", "B")
        control = record("C", "B", "control")
        before = snapshot(control, rule, links=(link(control, rule, "controls"),))
        after = snapshot(revised)
        row = retirement(control, before, after, "security")
        self.assertEqual(states(compare(before, after, row._replace(revision="A")))["C"],
                         "review_required")
        self.assertEqual(states(compare(before, after, row))["C"], "reviewed")

    def test_claim_requires_accepted_qa_for_every_current_scope_rule(self):
        first, second = record("R-1"), record("R-2")
        qa_first, qa_second = record("T-1", kind="qa"), record("T-2", kind="qa")
        claim = record("M", kind="claim")
        verifies_first = link(qa_first, first, "verifies")
        verifies_second = link(qa_second, second, "verifies")
        edges = (link(claim, first), link(claim, second), verifies_first, verifies_second,
                 link(claim, qa_first, "substantiated_by"),
                 link(claim, qa_second, "substantiated_by"))
        after = snapshot(first, second, qa_first, qa_second, claim, links=edges)
        gtm = acceptance(claim, (first, second, qa_first, qa_second), edges, "gtm")
        first_ok = acceptance(qa_first, (first,), (verifies_first,), "qa")
        second_ok = acceptance(qa_second, (second,), (verifies_second,), "qa")
        self.assertEqual(states(compare(snapshot(), after, first_ok, second_ok))["M"],
                         "review_required")
        for qa_row in (second_ok._replace(role="gtm"), second_ok._replace(basis_sha256="0" * 64),
                       second_ok._replace(decision="hold")):
            with self.subTest(qa_row=qa_row):
                self.assertEqual(states(compare(snapshot(), after, gtm, first_ok, qa_row))["M"],
                                 "review_required")
        report = compare(snapshot(), after, gtm, first_ok, second_ok)
        self.assertEqual(states(report)["M"], "reviewed")
        claim_finding = report["findings"][0]
        self.assertEqual([item["id"] for item in claim_finding["sources"]],
                         ["M", "R-1", "R-2", "T-1", "T-2"])

    def test_claim_proof_must_be_direct_approved_and_use_verifies(self):
        rule = record("R")
        qa = record("T", kind="qa")
        claim = record("M", kind="claim")
        scope = link(claim, rule)
        proof = link(claim, qa, "substantiated_by")
        verifies = link(qa, rule, "verifies")
        for edges, dependencies, qa_edges in (
            ((proof, verifies), (qa, rule), (verifies,)),
            ((scope, proof._replace(state="draft"), verifies), (rule,), (verifies,)),
            ((scope, proof, verifies._replace(state="draft")), (rule, qa), ()),
            ((scope, proof, link(qa, rule)), (rule, qa), (link(qa, rule),)),
        ):
            with self.subTest(edges=edges):
                approved = [edge for edge in edges if edge.state == "approved"]
                gtm = acceptance(claim, dependencies, approved, "gtm")
                qa_ok = acceptance(qa, (rule,) if qa_edges else (), qa_edges, "qa")
                after = snapshot(rule, qa, claim, links=edges)
                self.assertEqual(states(compare(snapshot(), after, gtm, qa_ok))["M"],
                                 "review_required")

