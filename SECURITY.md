# Security policy

Do not open a public issue. Use GitHub private vulnerability reporting: open the **Security** tab of [repository](https://github.com/QidarSarhan/release-thread) and choose [**Report a vulnerability**](https://github.com/QidarSarhan/release-thread/security/advisories/new). Use a minimal synthetic reproduction and include the environment and affected version.

## Input boundary

Use synthetic or human-redacted files under a user-controlled root without concurrent untrusted writers. Treat CSV, Markdown and reports as untrusted data. The resolver rejects rooted and remote paths, traversal, alternate data streams, symlinks and reparse points, bounds file and graph reads, and checks containment and file type. The CLI reads local files and contains no network client, telemetry, subprocess execution or credential lookup. Keep embedded links and instructions inert and escape terminal controls, Markdown and HTML when rendering.

Where supported, the reader opens each directory and file relative to a checked directory descriptor with `O_NOFOLLOW`. Other platforms, including Windows, recheck parent identities by path. All platforms check the opened file identity, size and modification time and recheck inputs at the end of loading. These checks cannot guarantee a consistent snapshot against hostile writers, especially on systems without descriptor-relative opens.

See the [limits](skills/release-thread/references/limits.md) for report expansion and rendering budgets. Build in a trusted checkout. The builder rejects linked sources and caps each source at 1 MiB before decoding. Build errors return 1.

Distribution builds reserve `dist/.publishing`, stage both files, withdraw the old checksum first and restore prior outputs on installation errors. Each replacement is atomic. Readers can see a missing file between replacements. After interruption or failed recovery, first ensure no publisher is running. Preserve the staging directory and any `.old` files outside `dist`, rebuild and verify the archive against SHA256SUMS before distribution.

The unit suite includes resolver and rendering cases. Run it on the target filesystem. Check host data access separately with the synthetic snapshots and redact inputs before sharing.
