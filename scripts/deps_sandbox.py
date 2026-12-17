"""Run an argument vector and its children offline. Never retry on the host."""
import os
from pathlib import Path
import platform
import re
import struct
import subprocess
import sys
import tempfile


def backend():
    """Installed candidate. Availability is established only by launching it."""
    binary = {'darwin': '/usr/bin/sandbox-exec', 'linux': '/usr/bin/bwrap'}.get(sys.platform)
    return binary if binary and os.access(binary, os.X_OK) else None


def _xcode_developer():
    # Consult the system selection only. Ignore project environment overrides.
    selected = subprocess.run(['/usr/bin/xcode-select', '-p'], cwd='/', env={},
                              capture_output=True, text=True)
    if selected.returncode == 0:
        developer = Path(selected.stdout.strip()).resolve()
        if re.fullmatch(r'/Applications/Xcode(?:_[0-9]+(?:\.[0-9]+)*)?\.app/Contents/Developer', str(developer)):
            return developer


def _seatbelt(root, protected, scratch, developer):
    # Path strings are profile parameters. No project text is evaluated as policy.
    profile = """
(version 1)
(deny default)
(allow process-exec process-fork sysctl-read)
(allow process-info* signal (target same-sandbox))
(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/usr") (subpath "/bin") (subpath "/sbin")
 (subpath "/System") (subpath "/Library/Developer")
 (literal "/private/etc/localtime") (subpath "/private/var/db/timezone")
 (literal "/dev/zero") (literal "/dev/random") (literal "/dev/urandom")
 (literal "/dev/null") (subpath "/dev/fd"))
(allow file-write-data (literal "/dev/null"))
(allow file-read* file-write* (subpath (param "ROOT")) (subpath (param "TMP")))
"""
    args = ['-D', f'ROOT={root}', '-D', f'TMP={scratch}']
    if developer:
        args += ['-D', f'XCODE={developer}']
        profile += '(allow file-read* (subpath (param "XCODE")))\n'
    pinned = set()
    for i, path in enumerate(protected):
        args += ['-D', f'RO{i}={path}']
        profile += f'(allow file-read* (subpath (param "RO{i}")))\n'
        profile += f'(deny file-write* (subpath (param "RO{i}")))\n'
        if root in path.parents:
            pinned.update(p for p in path.parents if p == root or root in p.parents)
    # Renaming a parent would move a dependency outside its read-only rule.
    for i, path in enumerate(sorted(pinned)):
        args += ['-D', f'PIN{i}={path}']
        profile += f'(deny file-write-unlink (literal (param "PIN{i}")))\n'
    return args + ['-p', profile, '--']


def _bubblewrap(root, protected, scratch, rules):
    # A network namespace alone leaves filesystem Unix sockets reachable.
    # Deny socket creation (including via io_uring) and reject alternate ABIs.
    abi = {'x86_64': (0xc000003e, 41), 'aarch64': (0xc00000b7, 198)}.get(platform.machine())
    if not abi:
        raise ValueError('unsupported Linux architecture')
    arch, socket = abi
    # Classic BPF over struct seccomp_data. Return EPERM on denied calls.
    program = [(0x20, 0, 0, 4), (0x15, 0, 4, arch), (0x20, 0, 0, 0),
               (0x35, 2, 0, 0x40000000), (0x15, 1, 0, socket), (0x15, 0, 1, 425),
               (0x06, 0, 0, 0x50001), (0x06, 0, 0, 0x7fff0000)]
    rules.write(b''.join(struct.pack('=HBBI', *row) for row in program))
    rules.seek(0)
    args = ['--unshare-all', '--new-session', '--die-with-parent', '--cap-drop', 'ALL',
            '--seccomp', str(rules.fileno()), '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp']
    for path in ('/usr', '/bin', '/sbin', '/lib', '/lib64', '/etc/ld.so.cache', '/etc/alternatives'):
        args += ['--ro-bind-try', path, path]
    args += ['--bind', root, root, '--bind', scratch, scratch]
    for path in protected:
        args += ['--ro-bind', path, path]
    return args + ['--remount-ro', '/', '--chdir', root, '--']


def run(argv, root, protected, env):
    """Caller supplies a sanitized environment and existing read-only paths."""
    try:
        binary = backend()
        if not binary:
            raise ValueError('offline isolation requires macOS sandbox-exec or Linux /usr/bin/bwrap')
        root = Path(root)
        if root.resolve(strict=True) != root or not root.is_dir() or root.parent == root or not argv:
            raise ValueError('expected a canonical workspace and command')
        paths = sorted(set(map(Path, protected)), key=lambda p: len(p.parts))
        for path in paths:
            if path.resolve(strict=True) != path or path in (root, *root.parents):
                raise ValueError('protected paths must be canonical and cannot contain the workspace')
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            scratch = Path(tmp).resolve()
            clean = dict(env, HOME=str(scratch), TMPDIR=str(scratch), TMP=str(scratch),
                         TEMP=str(scratch), XDG_CACHE_HOME=str(scratch / 'cache'),
                         XDG_CONFIG_HOME=str(scratch / 'config'))
            opts = dict(cwd=root, env=clean, stdin=subprocess.DEVNULL)
            if sys.platform == 'darwin':
                developer = _xcode_developer()
                if developer:
                    # The /usr/bin/python3 launcher may start xcodebuild, which
                    # requires GUI frameworks outside the allowed developer tree.
                    tools = developer / 'usr/bin'
                    clean['PATH'] = str(tools) + ':' + clean.get('PATH', os.defpath)
                    if argv[0] == '/usr/bin/python3':
                        argv = [str(tools / 'python3'), *argv[1:]]
                args = _seatbelt(root, paths, scratch, developer)
                return subprocess.run([binary, *args, *argv], **opts).returncode
            with tempfile.TemporaryFile(dir=scratch) as rules:
                args = _bubblewrap(root, paths, scratch, rules)
                return subprocess.run([binary, *args, *argv], pass_fds=(rules.fileno(),), **opts).returncode
    except (OSError, ValueError, RuntimeError) as error:
        print(f'ca deps: unable to run offline: {error}', file=sys.stderr)
        return 125
