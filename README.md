# Release Thread

<p align="center"><img src="docs/banner.svg" alt="Release Thread follows changed release records to human review."></p>

**Status** · [v0.1.0](https://github.com/QidarSarhan/release-thread/releases/tag/v0.1.0), first public release.

**A rule changed between releases. What needs another look?** Release Thread compares two snapshots of your release records, follows the links between them and lists the records that need human review, with source paths and anchors. People make the final decision.

## Quick install

```bash
npx skills add QidarSarhan/release-thread
```

[![skills.sh](https://skills.sh/b/QidarSarhan/release-thread)](https://skills.sh/QidarSarhan/release-thread)

Release Thread v0.1.0 compares release snapshots and identifies records for human review.

## Quick Start

Run from the product root. On Windows, replace `python3` with `py -3`.

```sh
python3 -I skills/release-thread/scripts/release_thread.py demo
python3 -I skills/release-thread/scripts/release_thread.py demo --stage reviewed
```

The fictional CSV export rule changes from workspace members (`R-EXPORT@A`) to workspace admins only (`R-EXPORT@B`). QA needs to recheck admin export and member denial. Security needs to reconfirm the role control. The draft claim “Every workspace member can export CSV” is on hold in the baseline. Follow its dependency to revision A and the source anchors for both rule revisions. The unrelated date-format check stays outside the expected findings.

Expected changed-stage summary and exit code 1. The unit suite compares stdout and exit codes for both synthetic stages.

```text
Summary
Changes: 1
Review required: 4
Reviewed: 0
Coverage gaps: 4
```

The reviewed fixture narrows the claim to admins, records synthetic QA outcomes for both roles, and carries fresh product, security, and GTM decisions. The historical draft link remains visible as a coverage gap. Expected exit code is 0. Both expected reports are in the [synthetic demo transcript](docs/demo/release-thread-output.txt).

## Use your snapshots

<p align="center"><img src="docs/flow.svg" alt="Compare before and after snapshots, trace linked records, and identify rechecks and coverage gaps."></p>

Explicitly ask “Use $release-thread to run the demo,” “Use $release-thread to validate this snapshot,” or “Use $release-thread to review these two snapshots.” For validation and review, supply a local root and relative snapshot directories.

Reports provide source paths and anchors. The skill does not open cited excerpts for display.

- [Skill commands](skills/release-thread/SKILL.md)
- [Snapshot and report contract](skills/release-thread/references/input-format.md)
- [Limits](skills/release-thread/references/limits.md)
- [Security policy](SECURITY.md)

Apache-2.0 licensed.

## Install

Build `dist/release-thread-skill.zip` with `python3 -I tools/build.py --dist`. The archive contains the standalone `release-thread/` skill folder.

Copy the full `skills/release-thread/` directory from the checkout to the matching project location. Each path below ends at the installed skill directory.

| Host | Project location |
| --- | --- |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/release-thread/` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/release-thread/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/release-thread/` |
| [GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills) | `.github/skills/release-thread/` |
| [Cursor](https://cursor.com/docs/context/skills) | `.cursor/skills/release-thread/` |
| [OpenCode](https://opencode.ai/docs/skills/) | `.opencode/skills/release-thread/` |
| [Claude](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) | In Customize > Skills, upload a ZIP with `release-thread/` at the archive root and `release-thread/SKILL.md` inside it. |

Ask the host to use release-thread explicitly. Check discovery with a synthetic example before supplying your own inputs. CI covers the terminal workflow and package checks.

## Verified

These checks are configured in CI. See the workflow runs for results by commit.

| Check | CI command and scope | Runner and Python |
| --- | --- | --- |
| Unit tests | `python -I -W error -m unittest discover -s tests`. Snapshot validation, review findings, resolver cases and both synthetic transcripts. | Ubuntu and Windows on 3.11, macOS on 3.14 |
| Package check | `python -I tools/build.py --check` | Ubuntu and Windows on 3.11, macOS on 3.14 |

[CI workflow runs](https://github.com/QidarSarhan/release-thread/actions/workflows/ci.yml)
