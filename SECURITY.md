# Security policy

Do not open a public issue. Use GitHub private vulnerability reporting: open the **Security** tab of https://github.com/QidarSarhan/release-thread and choose **Report a vulnerability**. Use a minimal synthetic reproduction and include the environment and affected version.

## Planned input boundary

Use synthetic or human-redacted files under a user-controlled root without concurrent untrusted writers. Treat CSV, Markdown and reports as untrusted data. The intended resolver rejects rooted and remote paths, traversal, alternate data streams, symlinks and reparse points, bounds file and graph reads, and checks containment and file type. The planned CLI uses local reads and excludes networking, telemetry, subprocess execution and credential lookup. Keep embedded links and instructions inert and escape terminal controls, Markdown and HTML when rendering.

On platforms with `O_NOFOLLOW`, the reader uses it for the final path component and checks the opened descriptor with `fstat` for regular-file type and the device and inode recorded by `lstat`. Windows uses the existing path checks. Parent directories can change between checks and open, and file contents can change after open.

The builder rejects multiply linked source files. Snapshot input limits can still permit reports that exhaust available memory. A chain of about 9,000 rules with one changed rule at the dependency end can retain about 40.5 million path entries and construct about 81 million source citation dictionaries across both snapshots before rendering the report in memory. The memory threshold is **UNVERIFIED**.

Runtime enforcement on Windows and POSIX, renderer escaping, runtime data handling and host behavior for these changes are **UNPROVEN**. Use human redaction before supplying files or sharing reports.
