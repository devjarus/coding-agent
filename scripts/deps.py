"""Host-approved offline dependency trees. The agent has no approval or download API."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shlex
import stat
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dependency_guard import DEPENDENCIES, unsafe
from deps_inputs import inventory
import deps_sandbox

# A repository, shell variable, or replacement HOME cannot choose the trust store.
BASE = Path(pwd.getpwuid(os.getuid()).pw_dir) / '.config/coding-agent/deps'
ADAPTERS = {'npm': 'NODE_PATH', 'pip': 'PYTHONPATH', 'go': 'GOMODCACHE',
            'cargo': 'CARGO_HOME', 'docker': 'CA_OCI_LAYOUT'}
ENV = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin', LANG='en_US.UTF-8',
           npm_config_offline='true', npm_config_ignore_scripts='true',
           PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', PYTHONNOUSERSITE='1',
           PYTHONDONTWRITEBYTECODE='1', UV_OFFLINE='1', GOPROXY='off',
           GOTOOLCHAIN='local', CARGO_NET_OFFLINE='true')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def profile(root):
    return BASE / digest(os.fsencode(root))


def configured(root):
    try:
        profile(root).lstat()  # An invalid or revoked profile must never enable fallback.
        return True
    except FileNotFoundError:
        return False


def required(root):
    return configured(root) or bool(os.environ.get('CA_DEPS_REQUIRED'))


def request(root, *, strict=False):
    data = dict(policy=1, project=str(root), target=sys.platform + '-' + platform.machine(),
                **inventory(root, strict=strict))
    data['fingerprint'] = digest(json.dumps(data, sort_keys=True).encode())
    data['profile'] = str(profile(root))
    return data


def trusted(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or info.st_uid not in (0, os.getuid()) or info.st_mode & 0o022
            or not directory and (info.st_nlink != 1 or info.st_mode & 0o6000)):
        raise ValueError('unsafe host path: ' + str(path))


def tree_hash(root):
    """Bind the paths, file contents and permissions of the entire prepared graph."""
    def fail(error):
        raise error
    result = hashlib.sha256()
    trusted(root, directory=True)
    for directory, dirs, files in os.walk(root, onerror=fail):
        dirs.sort()
        subdirs = set(dirs)
        for name in dirs + sorted(files):
            path = Path(directory) / name
            is_dir = name in subdirs
            trusted(path, directory=is_dir)
            info = path.stat()
            result.update(os.fsencode(path.relative_to(root)) + b'\0')
            result.update(str(info.st_mode).encode() + b'\0')
            if not is_dir:
                content = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        content.update(chunk)
                result.update(content.digest())
    return result.hexdigest()


def host_directory(root):
    store = profile(root)
    if (store.resolve() != store or root in store.parents or store in root.parents
            or root == store or ':' in str(store)):
        raise ValueError('host approval must be separate from the checkout')
    for path in (BASE.parent.parent, BASE.parent, BASE, store):
        trusted(path, directory=True)
    return store


def validate_artifact(item):
    if not all(isinstance(item.get(k), str) and item[k].strip()
               for k in ('name', 'publisher', 'version', 'source', 'sha256')):
        raise ValueError('missing upstream identity')
    url = urlsplit(item['source'])
    if (url.scheme != 'https' or not url.hostname or url.username is not None
            or not re.fullmatch('[a-f0-9]{64}', item['sha256'])):
        raise ValueError('expected official HTTPS source and SHA-256')


def verify(root, data):
    managers = set(data['managers'])
    if managers - ADAPTERS.keys():
        raise ValueError('unsupported dependency manager')
    env, paths = ENV.copy(), []
    if not configured(root):
        if managers:
            raise ValueError('missing host approval, use ca deps request')
        return env, paths
    store = host_directory(root)
    approval = store / 'approval.json'
    trusted(approval)
    policy = json.loads(approval.read_bytes())
    if policy['fingerprint'] != data['fingerprint']:
        raise ValueError('project, platform, policy or dependency inputs changed')
    if datetime.date.fromisoformat(policy['expires']) < datetime.datetime.now(datetime.timezone.utc).date():
        raise ValueError('dependency approval expired')
    bundles = policy['bundles']
    if set(bundles) != managers:
        raise ValueError('approval must cover exactly the requested managers')
    for name in sorted(managers):
        bundle = bundles[name]
        artifacts = bundle['artifacts']
        if not isinstance(artifacts, list) or (not artifacts and bundle['tree_sha256'] != digest(b'')):
            raise ValueError('missing verified artifact list')
        for artifact in artifacts:
            validate_artifact(artifact)
        path = store / name
        if tree_hash(path) != bundle['tree_sha256']:
            raise ValueError('dependency tree changed: ' + name)
        paths.append(path)
        env[ADAPTERS[name]] = str(path)
    return env, paths


def main(args):
    root = Path.cwd().resolve()
    if len(args) == 4 and args[0] == 'guard':
        # No project walk or subprocess on the ordinary guard path.
        if unsafe(args[2]):
            raise ValueError(DEPENDENCIES)
        proof = args[3] in ('test', 'run')
        print('offline' if proof and required(Path(args[1]).resolve()) else 'direct')
        return 0
    if not args or args == ['status']:
        print(json.dumps(dict(profile=str(profile(root)), offline_proof=required(root),
                              sandbox_candidate=deps_sandbox.backend(), host_isolation='unknown')))
        return 0
    run = args[:2] == ['run', '--'] and len(args) > 2
    if not run and args not in (['request'], ['check']):
        raise ValueError('usage: ca deps status | request | check | run -- COMMAND ...')
    if run and unsafe(shlex.join(args[2:])):
        raise ValueError(DEPENDENCIES)
    data = request(root, strict=args != ['request'])
    if args == ['request']:
        print(json.dumps(data, indent=2))
        return int('unsupported' in data['managers'])
    env, paths = verify(root, data)
    if not run:
        print(json.dumps(dict(verified=data['managers'], fingerprint=data['fingerprint'])))
        return 0
    paths.extend(root / name for name in (*data['inputs'], '.git', '.coding-agent')
                 if (root / name).exists())
    return deps_sandbox.run(args[2:], root, paths, env)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        print(f'ca deps: {error}', file=sys.stderr)
        sys.exit(2)
