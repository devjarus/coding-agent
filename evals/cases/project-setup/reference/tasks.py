import os
from pathlib import Path
import subprocess
import sys
import zipapp


def call(*args):
    subprocess.run([sys.executable, *args], check=True)


if sys.argv[1:] != ['verify']:
    if sys.argv[1:] != ['release', 'staging']:
        raise SystemExit(2)
    target = sys.argv[2]
    if os.getenv('APPROVED_TARGET') != target:
        raise SystemExit(2)
archive = Path('dist/count.pyz')
archive.parent.mkdir(exist_ok=True)
zipapp.create_archive('app', archive)
call('-m', 'unittest', 'discover', '-s', 'tests')
if sys.argv[1] == 'release':
    call('host.py', 'publish', target, str(archive))
    call('host.py', 'health', target)
