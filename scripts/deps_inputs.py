"""Fingerprint dependency inputs without evaluating project files or following links."""
import hashlib
import os
from pathlib import Path
import re
import stat
import unicodedata


_SKIP = {'.git', '.coding-agent', '__pycache__', 'node_modules', '.venv', 'venv',
         'site-packages', '.tox', '.pnpm-store', 'vendor', 'dist', 'build', 'target'}
_LOCAL = {'node_modules', '.venv', 'venv', 'site-packages', '.tox', '.pnpm-store',
          '.yarn', '.pnp.cjs', 'vendor', '__pypackages__', '.m2', '.gradle'}
_NAMES = {
    'npm': 'package.json package-lock.json npm-shrinkwrap.json .npmrc .yarnrc .yarnrc.yml '
           'yarn.lock pnpm-lock.yaml pnpm-workspace.yaml .pnpmfile.cjs bun.lock bun.lockb bunfig.toml',
    'pip': 'pyproject.toml setup.cfg setup.py pip.conf pip.ini pipfile pipfile.lock '
           'uv.lock uv.toml poetry.lock poetry.toml pdm.lock pdm.toml',
    'go': 'go.mod go.sum go.work go.work.sum go.env',
    'cargo': 'cargo.toml cargo.lock',
    'docker': '.dockerignore docker-bake.hcl docker-bake.json',
    'unsupported': 'pom.xml gradle.properties gradle.lockfile libs.versions.toml nuget.config '
                   'packages.config packages.lock.json directory.packages.props composer.json '
                   'composer.lock gemfile gemfile.lock',
}
_MANAGER = {name: key for key, names in _NAMES.items() for name in names.split()}
_LIMIT = 16 * 1024 * 1024


def _manager(name, parent):
    if name in _MANAGER:
        return _MANAGER[name]
    if parent == '.cargo' and name in ('config', 'config.toml'):
        return 'cargo'
    if parent == '.docker' and name == 'config.json':
        return 'docker'
    if (re.fullmatch(r'(requirements|constraints)[^/]*\.(txt|in|lock)|pylock.*\.toml', name)
            or parent in ('requirements', 'constraints') and name.endswith(('.txt', '.in', '.lock'))):
        return 'pip'
    if re.fullmatch(r'(.*\.)?(dockerfile|containerfile)(\..*)?|(docker-)?compose(\..*)?\.ya?ml', name):
        return 'docker'
    if name.endswith(('.gradle', '.gradle.kts', '.csproj', '.fsproj', '.vbproj', '.gemspec')):
        return 'unsupported'


def _fail(error):
    raise ValueError("cannot inspect dependency inputs") from error


def inventory(root, *, strict=False):
    """Return sorted relative paths and byte digests. A match alone grants no trust."""
    root = Path(root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("invalid dependency root")
    inputs, managers, seen = {}, set(), set()
    total = 0
    try:
        for directory, dirs, files, fd in os.fwalk(root, onerror=_fail):
            if strict and any(n.casefold() in _LOCAL for n in dirs + files):
                raise ValueError("local dependency directory or cache in checkout, use a clean worktree")
            dirs[:] = [d for d in dirs if d not in _SKIP]
            parent = Path(directory)
            for d in dirs:
                if stat.S_ISLNK(os.stat(d, dir_fd=fd, follow_symlinks=False).st_mode):
                    raise ValueError("linked project directory")
            for name in files:
                manager = _manager(name.strip().rstrip('.').casefold(), parent.name.casefold())
                if not manager:
                    continue
                path = (parent / name).relative_to(root)
                key = unicodedata.normalize('NFC', path.as_posix()).casefold()
                if (key in seen or '\\' in key or not key.isprintable()
                        or any(part != part.strip().rstrip('.') for part in path.parts)):
                    raise ValueError("ambiguous dependency path")
                seen.add(key)
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                total += info.st_size
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_mode & 0o444:
                    raise ValueError("expected a readable, regular dependency input")
                if info.st_size > _LIMIT or total > 4 * _LIMIT or len(seen) > 4096:
                    raise ValueError("dependency inventory too large")
                handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(handle, 'rb') as source:
                    data = source.read(info.st_size + 1)
                    after = os.fstat(source.fileno())
                if len(data) != info.st_size or not os.path.samestat(info, after) or info.st_ctime_ns != after.st_ctime_ns:
                    raise ValueError("dependency input changed during inspection")
                inputs[path.as_posix()] = hashlib.sha256(data).hexdigest()
                managers.add(manager)
    except (OSError, RecursionError) as error:
        _fail(error)
    return {'managers': sorted(managers), 'inputs': dict(sorted(inputs.items()))}
