#!/usr/bin/env python3
"""Compare source bytes against a Git revision offline. No host token or cost estimates."""
import argparse
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENTRY = "skills/general/delivery-pipeline/SKILL.md"


def baseline(revision):
    listing = subprocess.check_output(
        ["git", "ls-tree", "-rl", revision, "--", "agents", "skills", "principles.md"],
        cwd=ROOT, text=True,
    )
    for line in listing.splitlines():
        metadata, path = line.split("\t", 1)
        if path.endswith(".md"):
            yield path, int(metadata.split()[-1])


def working_tree():
    for pattern in ("agents/*.md", "skills/**/*.md", "principles.md"):
        for path in ROOT.glob(pattern):
            yield path.relative_to(ROOT).as_posix(), path.stat().st_size


def measure(files):
    sizes = dict(files)
    roles = [n for p, n in sizes.items() if p.startswith("agents/")]
    skills = [n for p, n in sizes.items() if p.endswith("/SKILL.md")]
    return {
        "Agent prompts (count)": len(roles),
        "Skill entries (count)": len(skills),
        "Agent prompts (bytes)": sum(roles),
        "Skill entries (bytes)": sum(skills),
        "All skill Markdown (bytes)": sum(n for p, n in sizes.items() if p.startswith("skills/")),
        "Codex change request (bytes)": sizes[ENTRY] + sizes["agents/conductor.md"] + sizes["principles.md"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", nargs="?", default="24c1775", help="Git revision (default v7.3.3)")
    args = parser.parse_args()
    before, after = measure(baseline(args.baseline)), measure(working_tree())
    print(f"{'Source measure':31} {args.baseline:>10} {'workspace':>10} {'change':>9}")
    for name, old in before.items():
        new = after[name]
        print(f"{name:31} {old:10,d} {new:10,d} {new / old - 1:+9.1%}")
    print("Codex change request = delivery-pipeline + conductor + principles, read once each.")
    print("Rows overlap. Counts and source bytes do not measure host context, tokens, latency or cost.")
