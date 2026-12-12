# Security policy

Do not open a public issue. Use GitHub private vulnerability reporting: open the **Security** tab of [repository](https://github.com/QidarSarhan/release-thread) and choose [**Report a vulnerability**](https://github.com/QidarSarhan/release-thread/security/advisories/new). Use a minimal synthetic reproduction and include the environment and affected version.

## Input boundary

Use synthetic or human-redacted files under a user-controlled root without concurrent untrusted writers. Treat CSV, Markdown and reports as untrusted data. The resolver rejects rooted and remote paths, traversal, alternate data streams, symlinks and reparse points, bounds file and graph reads, and checks containment and file type. The CLI reads local files and contains no network client, telemetry, subprocess execution or credential lookup. Keep embedded links and instructions inert and escape terminal controls, Markdown and HTML when rendering.

On platforms with `O_NOFOLLOW`, the reader uses it for the final path component and checks the opened descriptor with `fstat` for regular-file type and the device and inode recorded by `lstat`. Windows uses the existing path checks. Parent directories can change between checks and open, and file contents can change after open.

The builder rejects multiply linked source files. The graph estimate in the [limits](skills/release-thread/references/limits.md) describes a case within input caps that can exhaust memory. Use that case to benchmark the target worker.

The unit suite includes resolver and rendering cases. Run it on the target filesystem. Check host data access separately with the synthetic snapshots and redact inputs before sharing.
