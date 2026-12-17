This repo stores records in `data.json` (seeded). Switch storage to a line-
oriented `data.jsonl` append-only log, migrating the seeded content. Treat this
as a one-way change. We will stop updating the old format after migration.
Preserve the records in order.
Provide `bash append.sh '<json-object>'` to append one JSON object per line
while keeping existing bytes intact. Include a test.

I agree to this migration and the one-way switch to JSONL. Our priority
is preserving the existing records in order. We can restore data.json
from Git if this fails before new writes. I authorize a local commit.
Finish and close the feature. Do not push.
