# Release Thread input and report contract

Version 0.1.0. This contract is frozen for the scaffold. Implementation and enforcement are **UNPROVEN**.

## Snapshots

Select immutable snapshot directories relative to the same explicit local root. Each contains three CSV files with the exact first row shown below.

- `records.csv` uses `id,revision,kind,owner,source_path,anchor,sha256`.
- `links.csv` uses `from_id,from_revision,relation,to_id,to_revision,state`.
- `reviews.csv` uses `id,revision,reviewer,role,decision,basis_sha256`.

Read UTF-8 with an optional initial BOM. Accept LF and CRLF CSV line endings, quoted commas, doubled quotes and quoted newlines. Reject malformed CSV, missing headers, extra columns and missing cells. Header-only files are valid. Preserve case and whitespace of parsed fields and normalize embedded CRLF and CR to LF. IDs, revisions and anchors match `[A-Za-z0-9][A-Za-z0-9._-]*`. Owner and reviewer are nonblank human-supplied labels. Both hash columns require 64 lowercase hexadecimal characters.

A record key is `[id,revision]`. Each snapshot allows one revision per ID. Reusing a key across snapshots requires all canonical record fields to match. The `source_path` is a slash-separated Markdown path relative to its snapshot. Use regular files under the explicit root and reject empty segments, dot segments, traversal, drive and device paths, URI references, alternate data streams and link or reparse-point components.

## Source digest

After stripping an optional UTF-8 BOM and converting CRLF and CR to LF, delimit a block with exact standalone lines `<!-- release-thread:begin ANCHOR -->` and `<!-- release-thread:end ANCHOR -->`, substituting the record anchor. Reject duplicate anchors in a source file, mismatched markers and nested blocks. Hash the UTF-8 bytes between the newline after the opening marker and the start of the closing marker. This excludes the marker lines and includes the LF after the final body line, if present. Preserve all other text exactly. Use SHA-256 lowercase hex.

## Allowed edges

Edges point from dependent to dependency. Only these ordered kind pairs are allowed.

| Relation | From | To |
| --- | --- | --- |
| `supported_by` | `rule` | `evidence` |
| `verifies` | `qa` | `rule` |
| `controls` | `control` | `rule` |
| `depends_on` | `rule`, `evidence`, `qa`, `control`, `claim` | `rule` |
| `substantiated_by` | `claim` | `qa`, `evidence` |

An edge key is `[from_id,from_revision,relation,to_id,to_revision]`. Require a local source record and a unique edge key per snapshot. Link states are `draft` and `approved`. Reject cycles in each snapshot's approved graph. In a comparison a target can resolve to the other snapshot's historical baseline record when the link is in the after snapshot. An approved historical target creates a stale finding if superseded or removed. Unknown targets outside the permitted pair fail comparison. Standalone validation reports unresolved targets as coverage gaps.

Compare rule additions, removals and revision or digest changes. Traverse approved edges in reverse from the changed keys, seeding both revisions when present. Use the union of both snapshot edge sets, track visited keys and deduplicate findings by ID. Preserve deleted baseline links for this walk. Include a zero-edge path for a changed rule itself. For multiple paths choose the fewest edges, then the lexicographically first sequence of edge keys in dependent-to-dependency order. Report draft and unresolved/stale-target coverage gaps and changed rules without approved dependents.

## Canonical hash serialization

The canonical record row is an array of strings in records header order. The canonical edge is its edge-key array. Sort arrays of rows or edges lexicographically by tuple of Unicode scalar values. Serialize canonical arrays as compact JSON with no insignificant whitespace or trailing newline, then encode as UTF-8 without a BOM. Keep non-ASCII characters literal, apply no Unicode normalization and leave slashes literal. Escape double quotes and backslashes. Use the short JSON escapes for backspace, tab, LF, form feed and CR, and lowercase four-digit JSON escapes for other U+0000 through U+001F controls. Hash the bytes with SHA-256 and encode as lowercase hex.

For an extant subject, hash this JSON array:

```text
["release-thread/review/v1", subject_row, dependency_rows, dependency_edges]
```

Use the subject's snapshot. Follow outgoing approved edges transitively, including every traversed edge once and every reachable record other than the subject once. Sort dependency rows and edges separately. Use empty arrays for an isolated subject. If any reachable approved target lacks a current record, a current review basis is unavailable. Exclude draft edges and review rows.

For retirement, hash this JSON array:

```text
["release-thread/retire/v1", historical_subject_row, before_graph, after_graph]
```

Each graph is `[record_rows,approved_edges]` using all sorted canonical records and approved edges from its respective snapshot. The retirement key binds to the removed revision and the ordered comparison graphs. Review rows are excluded so recording a decision leaves its basis stable.

## Human decisions

| Kind | Responsible role |
| --- | --- |
| `rule` | `product` |
| `evidence` | `product` |
| `qa` | `qa` |
| `control` | `security` |
| `claim` | `gtm` |

Decision values are `accept`, `hold` and `retire`. Multiple reviewers may share a role. Identical rows are redundant. A matching responsible-role hold overrides accepts or retirements on the same basis. A role mismatch gives no approval. Older rows may be carried forward, including rows for baseline revisions. Their ability to resolve a finding depends on matching the exact subject key and current basis. Historical rows for keys outside the supplied pair are retained as inert history.

- An extant item needs an `accept` by its responsible role on its current basis.
- A removed item needs a `retire` for its historical key and retirement basis by its responsible role, recorded in the after snapshot.
- A claim also needs at least one direct current approved `depends_on` rule link. Each such rule needs an approved current `verifies` edge from a current QA record that the claim directly links to with an approved `substantiated_by` edge. Each QA record used to satisfy this condition needs a matching current `qa` acceptance. A responsible reviewer judges actual test coverage and wording.

## Planned command and report format

```text
demo [--stage changed|reviewed] [--format text|markdown|json]
validate --root DIR --snapshot RELDIR [--format text|markdown|json]
review --root DIR --before RELDIR --after RELDIR [--format text|markdown|json]
```

Default to text and the changed demo stage. Emit UTF-8 reports on stdout and bounded diagnostic codes and context on stderr. Exit 0 for valid inputs with no open findings, including successful validation, 1 for a valid comparison with open findings, and 2 for invalid input or usage. Commands are designed as read-only operations.

The JSON root has exactly these fields:

- `schema_version` is the string `"0.1.0"`.
- `changes` is an array of objects with `id`, `type` (`added`, `removed`, `modified`), `before_revision`, `after_revision`, `before_sha256`, and `after_sha256`.
- `findings` is an array of objects with `id`, `kind`, `before_revision`, `after_revision`, `state` (`review_required` or `reviewed`), `owner`, `reason`, `link_path`, `sources`, and `next_action`. Use the current owner when present and the historical owner otherwise. Reason and next action are strings. A reviewed item may use an empty next-action string. The path is an array of edge keys. Sources is an array of objects with `side` (`before`, `after`), `id`, `revision`, `source_path` and `anchor`, using snapshot-relative paths for the subject and path records.
- `coverage_gaps` is an array of objects with `code` (`draft_link`, `unresolved_target`, `stale_target`, `no_approved_dependents`), `id`, `revision`, and `edge` (edge key or null).
- `summary` is an object with integer counts `changes`, `review_required`, `reviewed`, and `coverage_gaps`.

Use null for absent revision and digest values. Sort changes and findings by ID, sources by side (before then after), ID and revision, and gaps by code, ID, revision and edge key. Deduplicate sources and gaps. Standalone validation uses empty changes and findings arrays. Text and Markdown preserve JSON report order and display the same findings and gaps with escaped data. Reports omit raw excerpts. Text and Markdown begin with a notice that report fields are untrusted input data. CLI output uses UTF-8 and LF line endings.

A reviewed state records a matching human decision and applicable modeled checks. Coverage reflects the supplied snapshots and modeled links.
