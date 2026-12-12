# Limits

The snapshot loader applies these limits to each selected snapshot.

| Input | Limit |
| --- | --- |
| One CSV or Markdown file | 1 MiB before decoding |
| All CSV and referenced Markdown files | 16 MiB before decoding. A resolved Markdown file shared by multiple records counts once. |
| CSV rows | 10,000 data rows per table, plus the header. This caps the input graph at 10,000 records and 10,000 links. |
| CSV fields | 4,096 characters after decoding, newline normalization, and CSV unquoting |
| Snapshot and source paths | 16 slash-separated components each |

The report builds in memory. For a chain of about 9,000 rules with one changed rule at the dependency end, the graph implies about 40.5 million retained path entries and about 81 million source citation dictionaries across both snapshots. This is an allocation count estimate from the graph shape. Run `review` on a synthetic chain under your worker's memory cap to measure peak usage.

Use a user-controlled local filesystem without concurrent untrusted writers. The resolver checks path containment and rejects symbolic links, reparse points, multiply linked regular files, and nonregular inputs. The caller selects a local filesystem, including when the operating system exposes mounts as ordinary paths.

The model covers supplied records and typed links. Human reviewers judge evidence and claim wording. A matching decision records the supplied review basis. Use synthetic or human-redacted input.

Standalone validation reports historical targets as unresolved. Comparison can resolve them against the baseline and report stale approved links. Baseline draft links remain visible even when all affected records are reviewed. Inspect coverage gaps on exit 0.

Reports cite source paths and anchors. The skill does not open cited excerpts for display. Inspect owners, IDs, paths, and anchors before sharing a report. The CLI has no secret detection or redaction feature. Host file access and inference depend on the host.

CI configures CLI and package input checks. To check installed invocation and data access, compare the host's synthetic output with both Quick Start stages. Measure timing in the same host and workspace.
