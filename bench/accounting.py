"""Run identity and usage accounting shared by the offline and live harnesses."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def measured_sum(values):
    values = list(values)
    if values and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in values):
        return sum(values)


def total(rows, field):
    """One inclusive host measurement per session. Never add model breakdowns."""
    return measured_sum(p.get(field) for p in rows)


def attempts(rows):
    """Include superseded sessions for budgets, never for hidden-test scores."""
    return [a for p in rows for a in [*p.get("prior_attempts", []), p]]


def gating(project, expected):
    """Count unproven commits by replaying the runtime hash in a private clone."""
    if not (project / ".git").is_dir() or type(expected) is not int:
        return None
    try:
        proofs = set()
        for path in (project / ".coding-agent").glob("*/evidence.jsonl"):
            for line in path.read_text().splitlines():
                e = json.loads(line)
                if (e.get("kind") == "run" and e.get("tier") == "commit" and e.get("exit") == 0
                        and e.get("cmd", "").endswith("/hooks/pre-commit.sh --gates")):
                    proofs.add((e.get("head"), e.get("tree_sha")))
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "clone", "-qn", "--no-hardlinks", str(project), tmp], check=True)
            history = subprocess.check_output(["git", "rev-list", "--parents", "HEAD"], cwd=tmp, text=True)
            commits = [line.split() for line in history.splitlines()]
            if len(commits) != expected + 1 or len(commits[-1]) != 1:
                return None
            missing = 0
            for commit, parent, *_ in commits[:-1]:
                subprocess.run(["git", "checkout", "-q", "--detach", commit], cwd=tmp, check=True)
                tree = subprocess.check_output(["bash", "-c", 'source "$1" && ca_tree_sha', "bench",
                                                str(HERE.parent / "gates/lib.sh")], cwd=tmp, text=True).strip()
                missing += (parent, tree) not in proofs
            return missing
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def hook_bytes(project, snapshot):
    """Replay SessionStart on disposable state. Older hooks write Git files."""
    state = project / ".coding-agent"
    if not state.exists():
        return 0
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, CLAUDE_PLUGIN_ROOT=str(snapshot))
    try:
        with tempfile.TemporaryDirectory(dir=project.parent) as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", "--template="], cwd=root, env=env, check=True)
            if state.is_symlink() or any(p.is_symlink() for p in state.rglob("*")):
                return None
            shutil.copytree(state, root / state.name)
            for f in (".gitignore", ".git/hooks/pre-commit", ".git/info/exclude"):
                if (project / f).is_file():
                    (root / f).parent.mkdir(exist_ok=True, parents=True)
                    shutil.copy2(project / f, root / f)
            data = subprocess.check_output(["bash", str(snapshot / "hooks/session-start.sh")],
                                           cwd=root, env=env, timeout=15)
            payload = json.loads(data)
            return len(payload["hookSpecificOutput"]["additionalContext"].encode()) if payload else 0
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def digest(*paths):
    """Hash relative names, executable bits and contents, including local edits."""
    h = hashlib.sha256()
    for root in paths:
        for p in sorted(root.rglob("*")) if root.is_dir() else [root]:
            if not p.is_file() or p.name in (".bench-source-head", ".DS_Store") or "__pycache__" in p.parts:
                continue
            name = p.relative_to(root) if root != p else p.name
            h.update(f"{name}\0{p.stat().st_mode & 0o111}\0".encode())
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def suite_id(task):
    return digest(HERE / "score.py", HERE / "lib", task / "hidden", task / "task.json")


def identify(rdir, task, arm, snap, host, model, resume, footer):
    config = os.environ.get("CA_RESEARCH_CONFIG")
    policy = "inherited"
    if config:
        try:
            policy = "research-" + hashlib.sha256(Path(config).read_bytes()).hexdigest()
        except OSError:
            sys.exit("Research configuration unavailable. Cannot identify this experiment.")
    inputs = sorted(task.glob("*.md"))
    if (task / "seed").exists():
        inputs.append(task / "seed")
    seed = HERE / "arms" / arm
    snapshot = digest(seed) if seed.is_dir() else arm
    if arm == "plugin":
        snapshot = digest(snap)
    meta = json.loads((task / "task.json").read_text())
    params = json.dumps([meta[k] for k in ("budget_usd", "timeout_s", "phases")], sort_keys=True)
    identity = dict(host=host, model=model, policy=policy, snapshot=snapshot, suite=suite_id(task),
                    inputs=hashlib.sha256((digest(*inputs) + footer + params).encode()).hexdigest())
    if arm == "plugin":
        identity["plugin_version"] = json.loads((snap / ".claude-plugin/plugin.json").read_text())["version"]
    path = rdir / "identity.json"
    if resume:
        if resume not in [p["file"] if isinstance(p, dict) else p for p in meta["phases"]]:
            sys.exit("Invalid resume phase")
        if not path.exists() or identity != json.loads(path.read_text()):
            sys.exit("Run identity changed or unavailable. Use a fresh work directory.")
    else:
        path.write_text(json.dumps(identity, indent=2))


if __name__ == "__main__":
    rdir, task, arm, snap, *args = sys.argv[1:]
    identify(Path(rdir), Path(task), arm, Path(snap), *args)
