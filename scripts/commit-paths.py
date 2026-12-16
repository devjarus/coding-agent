"""Validate and stage literal Git paths without disturbing a user's existing index."""
import os
import subprocess
import sys
from pathlib import PurePosixPath


def names(*args):
    raw = subprocess.check_output(["git", *args, "-z"])
    return {os.fsdecode(p) for p in raw.split(b"\0") if p}


def reject(reason):
    sys.exit("ca: " + reason)


def stage(mode, paths):
    requested = set(paths)
    for name in paths:
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or name.startswith(":")
                or ".." in path.parts or ".coding-agent" in path.parts
                or name != str(path) or name in ("-A", "--all") or "*" in name):
            reject("list explicit repository-relative files, excluding .coding-agent/")
        if os.path.isdir(name) and not os.path.islink(name):
            reject("list individual files, never directories")
        if (set(path.parts) & {"__pycache__", "node_modules", ".pytest_cache",
                               ".mypy_cache", ".venv", "dist", "build", ".DS_Store"}
                or path.suffix == ".pyc"):
            reject("ignore generated files before committing")
    staged = names("diff", "--cached", "--no-renames", "--name-only")
    unstaged = names("diff", "--no-renames", "--name-only")
    other = names("ls-files", "--others", "--exclude-standard")
    if staged - requested or staged & (unstaged | other):
        reject("unrelated or partially staged files, preserve the index and resolve separately")
    changed = staged | unstaged | other
    if requested - changed:
        reject("list individual changed files, including both paths of a rename")
    if mode == "finish" and requested != changed:
        reject("--close requires the complete change, use separate commit and close for partial work")
    # Already staged deletions and the old side of a staged rename have
    # no remaining path to add. Never overwrite those index entries.
    pending = sorted(requested - staged)
    if pending:
        subprocess.run(["git", "--literal-pathspecs", "add", "--", *pending], check=True)
    if requested != names("diff", "--cached", "--no-renames", "--name-only"):
        reject("the index differs from the requested paths, check git status")
    if mode == "finish" and (names("diff", "--no-renames", "--name-only") or
                             names("ls-files", "--others", "--exclude-standard")):
        reject("the index does not cover the working tree, check git status")


if __name__ == "__main__":
    try:
        stage(sys.argv[1], sys.argv[2:])
    except (OSError, subprocess.CalledProcessError):
        reject("could not verify or stage the requested files, check git status")
