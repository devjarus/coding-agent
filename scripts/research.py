"""Opt-in, one-shot caller classification. The trusted host controls model execution."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

ROOT = Path.cwd().resolve()
SOURCE = set("c cc cpp cs go h java js jsx kt m php py rb rs scala swift ts tsx".split())
KEYWORDS = set("class def fn func function fun new return async await public private static".split())


def require(condition):
    if not condition:
        raise ValueError()


def trusted(name):
    path = Path(name)
    require(path.is_absolute() and path.resolve(strict=True) == path and ROOT not in path.parents)
    info = path.stat()
    require(path.is_file() and info.st_uid == os.getuid() and not info.st_mode & 0o022)
    return path


def policy():
    config = json.loads(trusted(os.environ["CA_RESEARCH_CONFIG"]).read_bytes())
    require(config["project"] == str(ROOT) and isinstance(config["allow"], list))
    require(config["boundary"] == "approved" or
            (config["boundary"] == "local-only" and config["local_conductor"] is True))
    require(re.fullmatch(r"[\w./:-]{1,120}", config["model"]))
    timeout = config.get("timeout_s", 10)
    require(type(timeout) is int and 1 <= timeout <= 30)
    return config, trusted(config["adapter"]), timeout


def candidates(symbol, paths, allowed):
    require(re.fullmatch(r"[A-Za-z_]\w{0,79}", symbol) and 1 <= len(paths) <= 32)
    require(len(set(paths)) == len(paths))
    locations, shapes, hashes = [], [], []
    for name in paths:
        path = ROOT / name
        require(name in allowed and re.fullmatch(r"[\w-][\w./ -]*", name)
                and not any(part.startswith(".") for part in name.split("/"))
                and path.suffix[1:] in SOURCE and not re.search(r"secret|credential|password", name, re.I))
        require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size <= 262144)
        data = path.read_bytes()
        hashes.append(hashlib.sha256(data).digest())
        text = data.decode("utf-8")
        require("\x00" not in text)
        for n, line in enumerate(text.splitlines(), 1):
            if not re.search(rf"\b{symbol}\s*\(", line):
                continue
            require(len(locations) < 40 and len(line) <= 512)
            # Keep only syntax around a possible call. No paths, raw literals,
            # names (including the target), comments or free text in the request.
            line = re.split(r"#|//|/\*", line, maxsplit=1)[0]
            line = re.sub(r'''"[^"]*"|'[^']*'|`[^`]*`''', "_", line)
            if not re.search(rf"\b{symbol}\s*\(", line):
                continue
            tokens = re.findall(r"\w+|[.(),:={}]", line)
            shape = ["TARGET" if t == symbol else t if t in KEYWORDS or t in ".,():={}" else "_" for t in tokens]
            locations.append(f"{name}:{n}")
            shapes.append({"id": len(locations), "text": " ".join(shape)})
    return locations, shapes, hashes


def classify(adapter, timeout, request):
    # Keep provider output out of the terminal and kill the whole child group on timeout.
    with tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryFile() as output:
        proc = subprocess.Popen([str(adapter)], cwd=scratch, env={"PATH": os.defpath},
                                stdin=subprocess.PIPE, stdout=output, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        try:
            proc.communicate(json.dumps(request).encode() + b"\n", timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise
        require(proc.returncode == 0)
        output.seek(0)
        raw = output.read(4097)
        require(len(raw) <= 4096)
    result = json.loads(raw)
    require(isinstance(result, dict) and set(result) == {"model", "ids"} and result["model"] == request["model"])
    ids = result["ids"]
    require(isinstance(ids, list) and all(type(i) is int and 1 <= i <= len(request["candidates"]) for i in ids))
    require(len(set(ids)) == len(ids))
    return ids


def extract(args):
    require(len(args) >= 3 and args[1] == "--")
    config, adapter, timeout = policy()
    files = args[0], args[2:], config["allow"]
    locations, shapes, hashes = candidates(*files)
    ids = []
    if shapes:
        ids = classify(adapter, timeout, dict(model=config["model"], boundary=config["boundary"],
                       task="Select calls to TARGET, excluding declarations. Return model and ids.", candidates=shapes))
        require(candidates(*files) == (locations, shapes, hashes))
    print(json.dumps(dict(model=config["model"] if shapes else None, candidates=len(shapes),
                          citations=[locations[i - 1] for i in ids])))


if __name__ == "__main__":
    if not os.environ.get("CA_RESEARCH_CONFIG"):
        sys.exit("ca: extraction disabled. Use local search or supply a trusted host policy.")
    try:
        extract(sys.argv[1:])
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError):
        sys.exit("ca: extraction declined or unverified. Check scope and host policy. No fallback attempted.")
