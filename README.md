# Release Thread

Release Thread v0.1.0 compares release snapshots and identifies records for human review.

## Synthetic demo

Run from the product root. On Windows, replace `python3` with `py -3`.

```sh
python3 -I skills/release-thread/scripts/release_thread.py demo
python3 -I skills/release-thread/scripts/release_thread.py demo --stage reviewed
```

The fictional CSV export rule changes from workspace members (`R-EXPORT@A`) to workspace admins only (`R-EXPORT@B`). QA needs to recheck admin export and member denial. Security needs to reconfirm the role control. The draft claim “Every workspace member can export CSV” is on hold in the baseline. Follow its dependency to revision A and the source anchors for both rule revisions. The unrelated date-format check stays outside the expected findings.

Expected changed-stage summary and exit code 1. CLI execution is **UNPROVEN**.

```text
Summary
Changes: 1
Review required: 4
Reviewed: 0
Coverage gaps: 4
```

The reviewed fixture narrows the claim to admins, records synthetic QA outcomes for both roles, and carries fresh product, security, and GTM decisions. The historical draft link remains visible as a coverage gap. Expected exit code is 0. Both expected reports are in the [synthetic demo transcript](docs/demo/release-thread-output.txt).

## Use your snapshots

Explicitly ask “Use $release-thread to run the demo,” “Use $release-thread to validate this snapshot,” or “Use $release-thread to review these two snapshots.” For validation and review, supply a local root and relative snapshot directories.

Reports provide source paths and anchors. The skill does not open cited excerpts for display.

- [Skill commands](skills/release-thread/SKILL.md)
- [Snapshot and report contract](skills/release-thread/references/input-format.md)
- [Limits](skills/release-thread/references/limits.md)
- [Security policy](SECURITY.md)

Runtime behavior, packaging, CI, installation, host data handling, and demo timing are **UNPROVEN**. Repository: https://github.com/QidarSarhan/release-thread. Apache-2.0 licensed. Name clearance is **UNPROVEN**; this is not a trademark search.
