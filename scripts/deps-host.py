"""Read-only measurement for a maintainer preparing a reviewed host profile."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deps import ADAPTERS, host_directory, request, tree_hash

if __name__ == '__main__':
    if sys.argv[1:] != ['measure']:
        sys.exit('usage from the checkout root: python3 -ISB /trusted/scripts/deps-host.py measure')
    try:
        root = Path.cwd().resolve()
        store = host_directory(root)
        data = request(root, strict=True)
        if set(data['managers']) - ADAPTERS.keys():
            sys.exit('unsupported dependency manager')
        print(json.dumps({'fingerprint': data['fingerprint'],
                          'tree_sha256': {m: tree_hash(store / m) for m in data['managers']}}, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
