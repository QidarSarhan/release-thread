# Synthetic workspace CSV export fixture

<!-- release-thread:begin export-control -->
Defensive control review: enforce the workspace admin role on the server before generating a CSV.
<!-- release-thread:end export-control -->

<!-- release-thread:begin pilot-evidence -->
Fictional pilot note: the pilot team needs CSV export and can assign an admin.
<!-- release-thread:end pilot-evidence -->

<!-- release-thread:begin export-claim -->
Revised claim: Workspace admins can export CSV.
<!-- release-thread:end export-claim -->

<!-- release-thread:begin date-rule -->
Exported dates use YYYY-MM-DD.
<!-- release-thread:end date-rule -->

<!-- release-thread:begin export-rule -->
Only workspace admins can export CSV.
<!-- release-thread:end export-rule -->

<!-- release-thread:begin date-check -->
Synthetic result: the date column uses YYYY-MM-DD.
<!-- release-thread:end date-check -->

<!-- release-thread:begin export-check -->
Synthetic results: a workspace admin can export CSV. A non-admin workspace member is denied and receives no CSV.
<!-- release-thread:end export-check -->
