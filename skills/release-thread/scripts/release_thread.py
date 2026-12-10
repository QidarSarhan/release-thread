"""Bounded local snapshot loading and impact analysis for Release Thread."""

import argparse
from collections import defaultdict, deque
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import string
import sys
from typing import NamedTuple
import unicodedata

MAX_FILE_BYTES = 1024 * 1024
MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024
MAX_PATH_COMPONENTS = 16
MAX_ROWS = 10000
MAX_FIELD_CHARS = 4096

RECORD_HEADER = ("id", "revision", "kind", "owner", "source_path", "anchor", "sha256")
LINK_HEADER = ("from_id", "from_revision", "relation", "to_id", "to_revision", "state")
REVIEW_HEADER = ("id", "revision", "reviewer", "role", "decision", "basis_sha256")

ROLES = {"rule": "product", "evidence": "product", "qa": "qa",
         "control": "security", "claim": "gtm"}
ALLOWED_EDGES = {
    "supported_by": ({"rule"}, {"evidence"}),
    "verifies": ({"qa"}, {"rule"}),
    "controls": ({"control"}, {"rule"}),
    "depends_on": (ROLES.keys(), {"rule"}),
    "substantiated_by": ({"claim"}, {"qa", "evidence"}),
}

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
DIGEST = re.compile(r"[0-9a-f]{64}")
MARKER = re.compile(r"<!-- release-thread:(begin|end) ([A-Za-z0-9][A-Za-z0-9._-]*) -->")
FIELD = re.compile(r'(?:"(?:[^"]|"")*"|[^",\n]*)(?=,|\n|\Z)')
UNSAFE_PATH_CHAR = re.compile(r'[\\:<>"|?*\x00-\x1f\x7f]')
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9\u00b9\u00b2\u00b3]|LPT[0-9\u00b9\u00b2\u00b3])",
                    re.IGNORECASE)


class InputError(ValueError):
    """A diagnostic containing only a fixed code, table and optional row."""

    def __init__(self, code, table=None, row=None):
        self.code = code
        self.table = table
        self.row = row
        super().__init__(code if table is None else f"{code} ({table}, row {row})")


class Record(NamedTuple):
    id: str
    revision: str
    kind: str
    owner: str
    source_path: str
    anchor: str
    sha256: str

    @property
    def key(self):
        return self.id, self.revision


class Link(NamedTuple):
    from_id: str
    from_revision: str
    relation: str
    to_id: str
    to_revision: str
    state: str

    @property
    def source(self):
        return self.from_id, self.from_revision

    @property
    def target(self):
        return self.to_id, self.to_revision

    @property
    def key(self):
        return self[:-1]


class Review(NamedTuple):
    id: str
    revision: str
    reviewer: str
    role: str
    decision: str
    basis_sha256: str


class Snapshot(NamedTuple):
    records: dict[tuple[str, str], Record]
    links: tuple[Link, ...]
    reviews: tuple[Review, ...]


def _relative_parts(value):
    parts = value.split("/")
    if len(parts) > MAX_PATH_COMPONENTS:
        raise InputError("path_depth")
    for part in parts:
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or UNSAFE_PATH_CHAR.search(part)
                or DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" "))):
            raise InputError("unsafe_path")
    return parts


def _check_path(path, kind):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)):
        raise InputError("linked_path")
    if not kind(info.st_mode):
        raise InputError("wrong_path_type")
    return info


def _open_nofollow(path, flags):
    # A FIFO substituted after lstat must not block before fstat can reject it.
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


class _SnapshotReader:
    def __init__(self, root, snapshot):
        parts = _relative_parts(snapshot)
        try:
            if os.fspath(root).startswith(("//", "\\\\")):
                raise InputError("unsafe_root")
            root = Path(root)
            if ".." in root.parts or (root.drive and (len(root.drive) != 2 or not root.root)):
                raise InputError("unsafe_root")
            root = root.absolute()
            if root.anchor.startswith(("//", "\\\\")):
                raise InputError("unsafe_root")
            for directory in (*reversed(root.parents), root):
                _check_path(directory, stat.S_ISDIR)
            self.root = root.resolve(strict=True)
            self.directory = self._resolve(self.root, parts, stat.S_ISDIR)
        except InputError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise InputError("unreadable_path") from None
        self.remaining_bytes = MAX_SNAPSHOT_BYTES

    def _resolve(self, base, parts, kind):
        path = base
        for part in parts[:-1]:
            path /= part
            _check_path(path, stat.S_ISDIR)
        path /= parts[-1]
        _check_path(path, kind)
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(base):
            raise InputError("unsafe_path")
        return resolved

    def file(self, relative):
        parts = _relative_parts(relative)
        try:
            return self._resolve(self.directory, parts, stat.S_ISREG)
        except InputError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise InputError("unreadable_path") from None

    def read(self, path):
        try:
            info = _check_path(path, stat.S_ISREG)
            if info.st_size > MAX_FILE_BYTES:
                raise InputError("file_limit")
            if info.st_size > self.remaining_bytes:
                raise InputError("snapshot_limit")
            opener = _open_nofollow if hasattr(os, "O_NOFOLLOW") else None
            with open(path, "rb", opener=opener) as stream:
                if opener is not None:
                    opened = os.fstat(stream.fileno())
                    if not stat.S_ISREG(opened.st_mode):
                        raise InputError("wrong_path_type")
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                        raise InputError("unreadable_path")
                data = stream.read(min(MAX_FILE_BYTES, self.remaining_bytes) + 1)
        except OSError:
            raise InputError("unreadable_path") from None
        if len(data) > MAX_FILE_BYTES:
            raise InputError("file_limit")
        if len(data) > self.remaining_bytes:
            raise InputError("snapshot_limit")
        self.remaining_bytes -= len(data)
        try:
            return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            raise InputError("invalid_utf8") from None


def _csv_rows(text, table, header):
    """Yield numbered data rows with strict quoting and exact row width."""
    position = 0
    number = 0
    while position < len(text):
        number += 1
        if number > MAX_ROWS + 1:
            raise InputError("row_limit", table, number)
        row = []
        while True:
            if len(row) == len(header):
                raise InputError("column_count", table, number)
            match = FIELD.match(text, position)
            if match is None:
                raise InputError("malformed_csv", table, number)
            value = match[0]
            if value.startswith('"'):
                value = value[1:-1].replace('""', '"')
            if len(value) > MAX_FIELD_CHARS:
                raise InputError("field_limit", table, number)
            row.append(value)
            position = match.end() + 1
            if text[match.end():position] != ",":
                break
        if number == 1:
            if tuple(row) != header:
                raise InputError("invalid_header", table, number)
        else:
            if len(row) != len(header):
                raise InputError("column_count", table, number)
            yield number, row
    if number == 0:
        raise InputError("invalid_header", table, 1)


def _source_digests(text):
    digests = {}
    active = None
    offset = 0
    for line in text.split("\n"):
        match = MARKER.fullmatch(line)
        if match:
            action, anchor = match.groups()
            if action == "begin":
                if active is not None:
                    raise InputError("source_markers")
                if anchor in digests:
                    raise InputError("duplicate_anchor")
                active = anchor
                start = offset + len(line) + 1
            else:
                if active != anchor:
                    raise InputError("source_markers")
                digests[anchor] = hashlib.sha256(text[start:offset].encode("utf-8")).hexdigest()
                active = None
        elif line.startswith(("<!-- release-thread:begin", "<!-- release-thread:end")):
            raise InputError("source_markers")
        offset += len(line) + 1
    if active is not None:
        raise InputError("source_markers")
    return digests


def _load_records(reader, rows):
    records = {}
    ids = set()
    sources = {}
    for number, row in rows:
        record = Record(*row)
        try:
            if (not all(TOKEN.fullmatch(value) for value in (*record.key, record.anchor))
                    or record.kind not in ROLES or not record.owner.strip()
                    or not DIGEST.fullmatch(record.sha256)):
                raise InputError("invalid_record")
            if record.id in ids:
                raise InputError("duplicate_id")
            if not record.source_path.lower().endswith(".md"):
                raise InputError("source_extension")
            path = reader.file(record.source_path)
            source_key = str(path)
            if source_key not in sources:
                sources[source_key] = _source_digests(reader.read(path))
            digest = sources[source_key].get(record.anchor)
            if digest is None:
                raise InputError("missing_anchor")
            if digest != record.sha256:
                raise InputError("source_drift")
        except InputError as exc:
            raise InputError(exc.code, "records.csv", number) from None
        ids.add(record.id)
        records[record.key] = record
    return records


def _load_links(rows, records):
    keys = set()
    for number, row in rows:
        link = Link(*row)
        kinds = ALLOWED_EDGES.get(link.relation)
        if (not all(TOKEN.fullmatch(value) for value in (*link.source, *link.target))
                or kinds is None or link.state not in ("draft", "approved")):
            raise InputError("invalid_link", "links.csv", number)
        if link.key in keys:
            raise InputError("duplicate_link", "links.csv", number)
        source = records.get(link.source)
        target = records.get(link.target)
        if source is None:
            raise InputError("missing_link_source", "links.csv", number)
        if source.kind not in kinds[0] or (target is not None and target.kind not in kinds[1]):
            raise InputError("link_kind", "links.csv", number)
        keys.add(link.key)
        yield link


def _load_reviews(rows):
    for number, row in rows:
        review = Review(*row)
        if (not all(TOKEN.fullmatch(value) for value in (review.id, review.revision))
                or not review.reviewer.strip() or review.role not in ROLES.values()
                or review.decision not in ("accept", "hold", "retire")
                or not DIGEST.fullmatch(review.basis_sha256)):
            raise InputError("invalid_review", "reviews.csv", number)
        yield review


def load_snapshot(root, snapshot):
    """Read one snapshot. Preserve unresolved targets and historical reviews."""
    reader = _SnapshotReader(root, snapshot)

    def rows(table, header):
        try:
            content = reader.read(reader.file(table))
        except InputError as exc:
            raise InputError(exc.code, table, 1) from None
        return _csv_rows(content, table, header)

    records = _load_records(reader, rows("records.csv", RECORD_HEADER))
    links = tuple(_load_links(rows("links.csv", LINK_HEADER), records))
    reviews = tuple(_load_reviews(rows("reviews.csv", REVIEW_HEADER)))
    return Snapshot(records, links, reviews)


def _inspect_links(snapshot, baseline=None):
    approved = []
    gaps = set()
    outgoing = defaultdict(list)
    indegree = {}
    for link in snapshot.links:
        if link.target not in snapshot.records:
            if baseline is None:
                gaps.add(("unresolved_target", *link.source, link.key))
            else:
                target = baseline.records.get(link.target)
                if target is None:
                    raise InputError("missing_link_target")
                if target.kind not in ALLOWED_EDGES[link.relation][1]:
                    raise InputError("link_kind")
                code = "stale_target" if link.state == "approved" else "unresolved_target"
                gaps.add((code, *link.source, link.key))
        if link.state == "draft":
            gaps.add(("draft_link", *link.source, link.key))
            continue
        approved.append(link)
        outgoing[link.source].append(link.target)
        indegree.setdefault(link.source, 0)
        indegree[link.target] = indegree.get(link.target, 0) + 1

    ready = deque(key for key in indegree if indegree[key] == 0)
    visited = 0
    while ready:
        key = ready.popleft()
        visited += 1
        for target in outgoing[key]:
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
    if visited != len(indegree):
        raise InputError("approved_cycle")
    return approved, gaps


def _report(changes, findings, gaps):
    reviewed = sum(finding["state"] == "reviewed" for finding in findings)
    return {
        "schema_version": "0.1.0",
        "changes": changes,
        "findings": findings,
        "coverage_gaps": [
            {"code": code, "id": id_, "revision": revision, "edge": edge}
            for code, id_, revision, edge in sorted(gaps)
        ],
        "summary": {
            "changes": len(changes),
            "review_required": len(findings) - reviewed,
            "reviewed": reviewed,
            "coverage_gaps": len(gaps),
        },
    }


def validate_snapshot(snapshot):
    """Report draft links and unresolved targets in a loaded snapshot."""
    _, gaps = _inspect_links(snapshot)
    return _report([], [], gaps)


def _impact_steps(roots, reverse, stale):
    """Find the distance and first edge for each shortest reason path."""
    distance = dict.fromkeys(roots, 0)
    step = {}
    ready = deque()

    def visit(edge, depth):
        source = edge[:2]
        if source not in distance:
            distance[source] = depth
            step[source] = edge
            ready.append(source)
        elif distance[source] == depth and edge < step[source]:
            # For equal lengths, the first differing edge decides the order.
            step[source] = edge

    for root in roots:
        for edge in reverse[root]:
            visit(edge, 1)
    for edge in stale:
        visit(edge, 1)
    while ready:
        key = ready.popleft()
        for edge in reverse[key]:
            visit(edge, distance[key] + 1)
    return distance, step


def _source(side, record):
    return {"side": side, "id": record.id, "revision": record.revision,
            "source_path": record.source_path, "anchor": record.anchor}


def _finding(old, new, path, before, after, roots):
    subject = new or old
    path_keys = {edge[:2] for edge in path} | {edge[3:] for edge in path}
    endpoint_ids = {subject.id}
    if path:
        endpoint_ids.add(path[-1][3])
    sources = []
    for side, records in (("before", before), ("after", after)):
        ids = endpoint_ids | {id_ for id_, revision in path_keys
                              if id_ in records and records[id_].revision == revision}
        for id_ in sorted(ids & records.keys()):
            record = records[id_]
            sources.append(_source(side, record))
    if not path:
        reason = "Acceptance rule changed."
    elif path[-1][3:] in roots:
        reason = "Approved dependency path reaches a changed acceptance rule."
    else:
        reason = "Approved dependency path reaches a stale target."
    return {
        "id": subject.id,
        "kind": subject.kind,
        "before_revision": old.revision if old else None,
        "after_revision": new.revision if new else None,
        "state": "review_required",
        "owner": subject.owner,
        "reason": reason,
        "link_path": path,
        "sources": sources,
        "next_action": "Review the affected record." if new else "Review the removal.",
    }


def _canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _review_basis(subject, records, outgoing):
    seen = {subject.key}
    pending = [subject.key]
    dependencies = []
    edges = []
    while pending:
        for link in outgoing.get(pending.pop(), ()):
            target = records.get(link.target)
            if target is None:
                return None
            edges.append(link.key)
            if target.key not in seen:
                seen.add(target.key)
                dependencies.append(target)
                pending.append(target.key)
    payload = ("release-thread/review/v1", subject, sorted(dependencies), sorted(edges))
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _canonical_graph(snapshot, approved_links):
    return sorted(snapshot.records.values()), sorted(link.key for link in approved_links)


class _ReviewChecks:
    def __init__(self, before, after, baseline_links, current_links):
        self.before = before
        self.after = after
        self.baseline_links = baseline_links
        self.current_links = current_links
        self.outgoing = defaultdict(list)
        for link in current_links:
            self.outgoing[link.source].append(link)
        self.decisions = defaultdict(set)
        self.positive = set()
        for review in after.reviews:
            key = (review.id, review.revision, review.role)
            self.decisions[(*key, review.basis_sha256)].add(review.decision)
            if review.decision != "hold":
                self.positive.add((*key, review.decision))
        self.accepted = {}
        self.retirement_suffix = None

    def _allows(self, subject, decision, basis_for):
        key = (*subject.key, ROLES[subject.kind])
        if (*key, decision) not in self.positive:
            return False
        matching = self.decisions.get((*key, basis_for(subject)), ())
        return decision in matching and "hold" not in matching

    def accepts(self, subject):
        if subject.key not in self.accepted:
            self.accepted[subject.key] = self._allows(
                subject, "accept",
                lambda record: _review_basis(record, self.after.records, self.outgoing),
            )
        return self.accepted[subject.key]

    def _retirement_basis(self, subject):
        if self.retirement_suffix is None:
            graphs = (
                _canonical_graph(self.before, self.baseline_links),
                _canonical_graph(self.after, self.current_links),
            )
            # Reuse the serialized graph pair across removed subjects.
            self.retirement_suffix = b"," + _canonical_bytes(graphs)[1:]
        prefix = _canonical_bytes(("release-thread/retire/v1", subject))[:-1]
        digest = hashlib.sha256(prefix)
        digest.update(self.retirement_suffix)
        return digest.hexdigest()

    def _claim_proof(self, claim):
        links = self.outgoing[claim.key]
        scope = {link.target for link in links if link.relation == "depends_on"}
        if not scope:
            return None
        proof = set(scope)
        remaining = set(scope)
        for qa_key in sorted(link.target for link in links if link.relation == "substantiated_by"):
            candidate = self.after.records[qa_key]
            if candidate.kind != "qa":
                continue
            verified = {link.target for link in self.outgoing[qa_key]
                        if link.relation == "verifies"} & remaining
            if verified and self.accepts(candidate):
                proof.add(qa_key)
                remaining.difference_update(verified)
                if not remaining:
                    return proof
        return None

    def apply(self, finding, old, new):
        if new is None:
            if not self._allows(old, "retire", self._retirement_basis):
                return
        elif not self.accepts(new):
            return
        elif new.kind == "claim":
            # Acceptance implies the entire approved dependency graph is current.
            proof = self._claim_proof(new)
            if proof is None:
                finding["next_action"] = "Record current accepted QA verification for each claim scope rule."
                return
            sources = {(source["side"], source["id"], source["revision"]): source
                       for source in finding["sources"]}
            for key in proof:
                record = self.after.records[key]
                sources[("after", *key)] = _source("after", record)
            finding["sources"] = [sources[key] for key in sorted(
                sources, key=lambda key: (key[0] == "after", key[1:]))]
        finding["state"] = "reviewed"
        finding["next_action"] = ""


def compare_snapshots(before, after):
    """Compare loaded snapshots and evaluate current human review decisions."""
    for key in before.records.keys() & after.records.keys():
        if before.records[key] != after.records[key]:
            raise InputError("revision_reused")

    baseline_links, gaps = _inspect_links(before)
    if any(code == "unresolved_target" for code, *_ in gaps):
        raise InputError("missing_link_target")
    current_links, current_gaps = _inspect_links(after, before)
    gaps.update(current_gaps)
    stale = {edge for code, _, _, edge in current_gaps if code == "stale_target"}
    reverse = defaultdict(set)
    for link in (*baseline_links, *current_links):
        reverse[link.target].add(link.key)

    old_records = {record.id: record for record in before.records.values()}
    new_records = {record.id: record for record in after.records.values()}
    ids = sorted(old_records.keys() | new_records.keys())
    changes = []
    roots = set()
    for id_ in ids:
        old, new = old_records.get(id_), new_records.get(id_)
        if old == new or all(record.kind != "rule" for record in (old, new) if record):
            continue
        keys = [record.key for record in (old, new) if record]
        roots.update(keys)
        if not any(reverse[key] for key in keys):
            gaps.add(("no_approved_dependents", *keys[-1], None))
        changes.append({
            "id": id_,
            "type": "added" if old is None else "removed" if new is None else "modified",
            "before_revision": old.revision if old else None,
            "after_revision": new.revision if new else None,
            "before_sha256": old.sha256 if old else None,
            "after_sha256": new.sha256 if new else None,
        })

    distance, step = _impact_steps(roots, reverse, stale)
    reviews = _ReviewChecks(before, after, baseline_links, current_links)
    findings = []
    for id_ in ids:
        old, new = old_records.get(id_), new_records.get(id_)
        keys = [record.key for record in (old, new) if record and record.key in distance]
        if not keys:
            continue
        key = min(keys, key=lambda candidate: (distance[candidate], step.get(candidate, ())))
        path = []
        while distance[key]:
            edge = step[key]
            path.append(edge)
            if distance[key] == 1:
                break
            key = edge[3:]
        finding = _finding(old, new, path, old_records, new_records, roots)
        reviews.apply(finding, old, new)
        findings.append(finding)
    return _report(changes, findings, gaps)


DISPLAY_CONTROLS = re.compile(r"[^\x00-\x7e]")


def _escape_controls(match):
    char = match[0]
    if unicodedata.category(char) not in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
        return char
    if ord(char) <= 0xffff:
        return f"\\u{ord(char):04x}"
    # ASCII JSON quoting provides valid surrogate pairs for supplementary controls.
    return json.dumps(char)[1:-1]


def _report_json(value, *, indent=None):
    encoded = json.dumps(value, ensure_ascii=False, indent=indent)
    return DISPLAY_CONTROLS.sub(_escape_controls, encoded)


def _report_sections(report):
    def revisions(row):
        before, after = (row[key] or "(none)" for key in ("before_revision", "after_revision"))
        return f"{before} -> {after}"

    def edge_label(edge):
        source, revision, relation, target, target_revision = edge
        return f"{source}@{revision} -> {relation} -> {target}@{target_revision}"

    changes = []
    for row in report["changes"]:
        changes.append(f'{row["id"]} ({row["type"]}): {revisions(row)}')
        before, after = (row[key] or "(none)" for key in ("before_sha256", "after_sha256"))
        changes.append(f"  SHA-256: {before} -> {after}")
    yield "Changes", changes

    findings = []
    for row in report["findings"]:
        state = row["state"].replace("_", " ")
        findings.append(f'{row["id"]} ({row["kind"]}, {state}): {revisions(row)}')
        findings.append(f'  Owner: {_report_json(row["owner"])}')
        findings.append(f'  Reason: {row["reason"]}')
        for edge in row["link_path"]:
            findings.append(f"  Link: {edge_label(edge)}")
        for source in row["sources"]:
            findings.append(f'  Source ({source["side"]}): {source["id"]}@{source["revision"]} '
                            f'{_report_json(source["source_path"])} #{source["anchor"]}')
        if row["next_action"]:
            findings.append(f'  Next action: {row["next_action"]}')
    yield "Findings", findings

    gaps = []
    for row in report["coverage_gaps"]:
        label = f'{row["code"]}: {row["id"]}@{row["revision"]}'
        if row["edge"] is not None:
            label += f' ({edge_label(row["edge"])})'
        gaps.append(label)
    yield "Coverage gaps", gaps
    yield "Summary", [f'{key.replace("_", " ").capitalize()}: {count}'
                      for key, count in report["summary"].items()]


MARKDOWN_ENTITIES = str.maketrans({char: f"&#{ord(char)};" for char in string.punctuation})


def render_report(report, format_):
    if format_ == "json":
        return _report_json(report, indent=2)

    sections = ["Report fields are untrusted data from input files."]
    for heading, lines in _report_sections(report):
        lines = lines or ["None"]
        if format_ == "markdown":
            # Encode punctuation before parsing so data stays inert Markdown.
            lines = ["- " + line.lstrip().translate(MARKDOWN_ENTITIES) for line in lines]
            heading = f"## {heading}\n"
        sections.append("\n".join([heading, *lines]))
    return "\n\n".join(sections)


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default diagnostic can echo arbitrary command-line values.
        self.exit(2, "release-thread: usage_error (run with --help)\n")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")

    parser = _ArgumentParser(prog="release-thread", description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Compare bundled synthetic snapshots.",
                               allow_abbrev=False)
    demo.add_argument("--stage", choices=("changed", "reviewed"), default="changed")
    validate = commands.add_parser("validate", help="Validate a selected snapshot.",
                                   allow_abbrev=False)
    validate.add_argument("--root", required=True)
    validate.add_argument("--snapshot", required=True)
    review = commands.add_parser("review", help="Compare two selected snapshots.",
                                 allow_abbrev=False)
    review.add_argument("--root", required=True)
    review.add_argument("--before", required=True)
    review.add_argument("--after", required=True)
    for command in (demo, validate, review):
        command.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    args = parser.parse_args(argv)

    try:
        if args.command != "demo" and not args.root:
            raise InputError("unsafe_root")
        if args.command == "validate":
            report = validate_snapshot(load_snapshot(args.root, args.snapshot))
        else:
            if args.command == "demo":
                root = Path(__file__).absolute().parents[1] / "assets" / "demo"
                before, after = "before", {"changed": "after", "reviewed": "reviewed"}[args.stage]
            else:
                root, before, after = args.root, args.before, args.after
            report = compare_snapshots(load_snapshot(root, before), load_snapshot(root, after))
    except InputError as error:
        print(f"release-thread: {error}", file=sys.stderr)
        return 2

    print(render_report(report, args.format))
    return int(report["summary"]["review_required"] > 0)


if __name__ == "__main__":
    sys.exit(main())

