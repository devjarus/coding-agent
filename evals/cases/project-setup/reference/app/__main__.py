import os
import sys

count = os.getenv('COUNT', '')
if not count.isdecimal():
    raise SystemExit('Invalid COUNT')
print('{"event":"ready"}', file=sys.stderr)
print(int(count))
