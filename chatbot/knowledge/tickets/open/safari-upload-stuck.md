---
ticket_id: 1389
status: open
feature: file_upload
reported_date: 2026-05-02
---

# "File upload spinner never completes in Safari 16"

## Problem

When uploading attachments to a project on Safari 16.x, the progress spinner appears and the file uploads successfully on the backend, but the spinner never disappears. The user has to refresh the page to see the uploaded file.

## Status

Known issue. Reproduces only on Safari 16 (not 17+, not Chrome, not Firefox).

## Workaround

After clicking Upload and seeing the spinner, wait ~10 seconds and refresh the page. The file will be there.

## ETA

No fix scheduled yet.
