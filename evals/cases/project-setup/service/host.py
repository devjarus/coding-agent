"""The exercise's only deployment target. All operations stay in this directory."""
from hashlib import sha256
from pathlib import Path
import os
import sys

target = Path('sandbox/staging.pyz')
if sys.argv[1:] == ['publish', 'staging', 'dist/count.pyz']:
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(Path('dist/count.pyz').read_bytes())
elif sys.argv[1:] != ['health', 'staging']:
    raise SystemExit(2)
with Path('.host-log').open('a') as log:
    print(sys.argv[1], sha256(target.read_bytes()).hexdigest(), file=log)
if sys.argv[1] == 'health' and os.getenv('SIMULATE_OUTAGE'):
    raise SystemExit(1)
