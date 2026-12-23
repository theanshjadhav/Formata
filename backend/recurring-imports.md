# Replay on recurring CSV imports

Use the existing import scheduler as the clock. For each batch, upload and
analyze a new dataset, wait for analysis to complete, then send one request
with the same private guest session and the x-formata workspace header.

    POST /api/v1/datasets/{new_dataset_id}/replay/{approved_preview_id}

Use the ID of a previously approved execution as the baseline. The API uses
its frozen operations even if the original draft has changed. Keep cookies
out of logs. The baseline must still be accessible within the 24-hour
retention window. After expiry, establish a new approved baseline.

- On 202, poll GET /api/v1/jobs/{job_id} until completed or failed.
  The result is a fresh preview ID. Inspect its diff and approve explicitly
  before downloading. Each POST schedules a new preview, so retain the job ID.
- Stop the schedule for review on 409. Verify analysis completed and check the
  reason. Require identical ordered headers, inferred types and engine version.
  Stop if any column's missing, numeric, date, unique, leading-zero or issue
  rate shifts by at least 10 percentage points, or a new numeric median falls
  outside the original range. Duplicate rate is checked across rows.
- On 404 or 410 check session and retention. On 422 review plan constraints.

These heuristics can miss changes in category mix and can flag small batches.
The workspace does not maintain a calendar or publish outputs automatically.
