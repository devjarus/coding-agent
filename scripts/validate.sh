#!/usr/bin/env bash
# Validate the published plugin shape and its load-bearing runtime contracts.
set -uo pipefail

PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
errors=0

pass() { printf '  ✓ %s\n' "$1"; }
error() { printf '  ✗ %s\n' "$1"; errors=$((errors + 1)); }

echo "coding-agent validator"

echo "▸ required structure"
required_files="
.claude-plugin/plugin.json
.codex-plugin/plugin.json
.agents/plugins/marketplace.json
.claude-plugin/marketplace.json
.mcp.json
settings.json
hooks/hooks.json
scripts/delivery.py
scripts/dependency_guard.py
scripts/design.py
scripts/deps.py
scripts/deps-host.py
scripts/deps_inputs.py
scripts/deps_sandbox.py
docs/concepts/dependency-enforcement.md
principles.md
README.md
ARCHITECTURE.md
AGENTS.md
CONTRIBUTING.md
CHANGELOG.md
roadmap.md
bench/README.md
"
for rel in $required_files; do
  [ -f "$PLUGIN_ROOT/$rel" ] || error "missing $rel"
done
[ -f "$PLUGIN_ROOT/test" ] && [ -x "$PLUGIN_ROOT/test" ] || error "./test missing or not executable"
for rel in agents gates hooks lib skills templates scripts evals docs/concepts; do
  [ -d "$PLUGIN_ROOT/$rel" ] || error "missing directory: $rel/"
done
for retired in v5 protocols checks scripts/setup-external-skills.sh \
               scripts/design-review.sh scripts/design-review-server.py scripts/design-review.html; do
  [ ! -e "$PLUGIN_ROOT/$retired" ] || error "retired runtime path still exists: $retired/"
done
[ "$errors" -eq 0 ] && pass "canonical root layout present; retired runtime absent"

echo "▸ JSON + manifests"
json_ok=1
for rel in .claude-plugin/plugin.json .codex-plugin/plugin.json .agents/plugins/marketplace.json .claude-plugin/marketplace.json .mcp.json settings.json hooks/hooks.json skills/freshness.json; do
  python3 -m json.tool "$PLUGIN_ROOT/$rel" >/dev/null 2>&1 \
    || { error "$rel is not valid JSON"; json_ok=0; }
done
[ "$json_ok" -eq 1 ] && pass "JSON files parse"

if python3 - "$PLUGIN_ROOT" <<'PY'
import json, re, sys
from pathlib import Path

root = Path(sys.argv[1])
version = json.loads((root / ".claude-plugin/plugin.json").read_text()).get("version")
codex = json.loads((root / ".codex-plugin/plugin.json").read_text()).get("version")
listing = json.loads((root / ".claude-plugin/marketplace.json").read_text())["plugins"][0]

# SemVer forbids leading zeros in purely numeric prerelease identifiers.
number = r"(?:0|[1-9][0-9]*)"
identifier = rf"(?:{number}|[0-9]*[a-zA-Z-][a-zA-Z0-9-]*)"
release = rf"{number}\.{number}\.{number}(?:-{identifier}(?:\.{identifier})*)?"
if not isinstance(version, str) or not re.fullmatch(release, version):
    raise SystemExit(f"Invalid Claude release version {version!r}")
if not isinstance(codex, str) or not re.fullmatch(re.escape(version) + r"(?:\+codex\.[0-9]{14})?", codex):
    raise SystemExit(f"Expected Codex version {version} with optional +codex.YYYYMMDDHHMMSS, got {codex!r}")
if listing.get("version") != version:
    raise SystemExit(f"Expected Claude marketplace version {version}")

badge = re.search(r"!\[Version\]\(https://img\.shields\.io/badge/version-([^\s)]+)-[^)]+\)",
                  (root / "README.md").read_text())
if not badge or badge[1] != version.replace("-", "--"):
    raise SystemExit(f"Expected README version badge for {version}")
latest = re.search(r"^## (.+)$", (root / "CHANGELOG.md").read_text(), re.MULTILINE)
if not latest or not latest[1].startswith(f"[{version}]"):
    raise SystemExit(f"Expected latest CHANGELOG heading to start with ## [{version}]")
PY
then
  pass "release versions agree across manifests, Claude marketplace, README and changelog"
else
  error "release metadata is invalid or inconsistent"
fi

manifest_ok=1
for role in conductor researcher worker reviewer; do
  python3 - "$PLUGIN_ROOT/.claude-plugin/plugin.json" "./agents/$role.md" <<'PY' >/dev/null 2>&1 || manifest_ok=0
import json,sys
raise SystemExit(0 if sys.argv[2] in json.load(open(sys.argv[1]))["agents"] else 1)
PY
done
manifest_count="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["agents"]))' "$PLUGIN_ROOT/.claude-plugin/plugin.json" 2>/dev/null || echo 0)"
[ "$manifest_ok" -eq 1 ] && [ "$manifest_count" -eq 4 ] \
  && pass "Claude manifest registers only the four canonical roles" \
  || error "Claude manifest agent list is not the canonical four-role set"

python3 - "$PLUGIN_ROOT/.claude-plugin/plugin.json" <<'PY' >/dev/null 2>&1 || error "Claude manifest must register only ./hooks/hooks.json"
import json,sys
raise SystemExit(0 if json.load(open(sys.argv[1])).get("hooks") == ["./hooks/hooks.json"] else 1)
PY
python3 - "$PLUGIN_ROOT/settings.json" <<'PY' >/dev/null 2>&1 || error "settings.json must select coding-agent:conductor"
import json,sys
raise SystemExit(0 if json.load(open(sys.argv[1])).get("agent") == "coding-agent:conductor" else 1)
PY

agent_count="$(find "$PLUGIN_ROOT/agents" -maxdepth 1 -name '*.md' | wc -l | tr -d ' ')"
skill_count="$(find "$PLUGIN_ROOT/skills" -name SKILL.md | wc -l | tr -d ' ')"
gate_count="$(find "$PLUGIN_ROOT/gates" -maxdepth 1 -name '*.sh' ! -name lib.sh | wc -l | tr -d ' ')"
template_count="$(find "$PLUGIN_ROOT/templates" -maxdepth 1 -type f | wc -l | tr -d ' ')"
mcp_count="$(jq -er '.mcpServers | objects | length' "$PLUGIN_ROOT/.mcp.json" 2>/dev/null || echo invalid)"
printf '  inventory: %s agents · %s skills · %s gates · %s templates · %s MCP servers\n' \
  "$agent_count" "$skill_count" "$gate_count" "$template_count" "$mcp_count"
[ "$agent_count" -eq 4 ] || error "expected 4 agents, found $agent_count"
[ "$skill_count" -eq 5 ] || error "expected 5 skills, found $skill_count"
[ "$gate_count" -eq 8 ] || error "expected 8 gates, found $gate_count"
[ "$template_count" -eq 12 ] || error "expected 12 templates, found $template_count"
[ "$mcp_count" = 0 ] || error "expected an empty MCP server map, found $mcp_count"

echo "▸ agent prompts"
agent_ok=1
for file in "$PLUGIN_ROOT"/agents/*.md; do
  rel="${file#$PLUGIN_ROOT/}"
  [ "$(head -1 "$file")" = "---" ] || { error "$rel has no frontmatter"; agent_ok=0; continue; }
  fm="$(awk 'NR==1{next} /^---$/{exit} {print}' "$file")"
  for key in name description model effort tools; do
    echo "$fm" | grep -qE "^$key:" || { error "$rel missing frontmatter '$key'"; agent_ok=0; }
  done
  base="$(basename "$file" .md)"
  name="$(echo "$fm" | sed -n 's/^name:[[:space:]]*//p' | head -1)"
  [ "$name" = "$base" ] || { error "$rel declares name '$name'"; agent_ok=0; }
  model="$(echo "$fm" | sed -n 's/^model:[[:space:]]*//p' | head -1)"
  [ "$model" = inherit ] || { error "$rel must inherit the user's model"; agent_ok=0; }
  effort="$(echo "$fm" | sed -n 's/^effort:[[:space:]]*//p' | head -1)"
  echo "$effort" | grep -qE '^(low|medium|high|xhigh|max)$' \
    || { error "$rel has unsupported effort '$effort'"; agent_ok=0; }
  lines="$(wc -l < "$file" | tr -d ' ')"; limit=300
  [ "$base" = conductor ] && limit=350
  [ "$lines" -le "$limit" ] || { error "$rel is $lines lines (limit $limit)"; agent_ok=0; }
done
[ "$agent_ok" -eq 1 ] && pass "agent frontmatter, names, models, effort, and size valid"

echo "▸ skills"
skill_ok=1
names_file="$(mktemp)"
while IFS= read -r file; do
  rel="${file#$PLUGIN_ROOT/}"
  [ "$(head -1 "$file")" = "---" ] || { error "$rel has no frontmatter"; skill_ok=0; continue; }
  fm="$(awk 'NR==1{next} /^---$/{exit} {print}' "$file")"
  name="$(echo "$fm" | sed -n 's/^name:[[:space:]]*//p' | head -1)"
  desc="$(echo "$fm" | sed -n 's/^description:[[:space:]]*//p' | head -1)"
  [ -n "$name" ] || { error "$rel missing name"; skill_ok=0; }
  [ -n "$desc" ] || { error "$rel missing description"; skill_ok=0; }
  [ "${#desc}" -le 250 ] || { error "$rel description exceeds 250 characters"; skill_ok=0; }
  lines="$(wc -l < "$file" | tr -d ' ')"
  [ "$lines" -le 500 ] || { error "$rel is $lines lines (limit 500)"; skill_ok=0; }
  printf '%s\n' "$name" >> "$names_file"
done < <(find "$PLUGIN_ROOT/skills" -name SKILL.md | sort)
dupes="$(sort "$names_file" | uniq -d)"
[ -z "$dupes" ] || { error "duplicate skill names: $(echo "$dupes" | tr '\n' ' ')"; skill_ok=0; }
rm "$names_file"
[ "$skill_ok" -eq 1 ] && pass "skill frontmatter, descriptions, uniqueness, and size valid"

echo "▸ shell + runtime paths"
shell_ok=1
bash -n "$PLUGIN_ROOT/test" || { error "./test has a Bash syntax error"; shell_ok=0; }
while IFS= read -r file; do
  rel="${file#$PLUGIN_ROOT/}"
  [ -x "$file" ] || { error "$rel is not executable"; shell_ok=0; }
  bash -n "$file" 2>/dev/null || { error "$rel has a Bash syntax error"; shell_ok=0; }
done < <(find "$PLUGIN_ROOT/gates" "$PLUGIN_ROOT/lib" "$PLUGIN_ROOT/hooks" \
  "$PLUGIN_ROOT/scripts" "$PLUGIN_ROOT/evals" "$PLUGIN_ROOT/bench" \
  -path "$PLUGIN_ROOT/evals/results" -prune -o -name '*.sh' -print | sort)
[ "$shell_ok" -eq 1 ] && pass "shell scripts executable and syntax-clean"

path_ok=1
while IFS= read -r ref; do
  rel="${ref#\$\{CLAUDE_PLUGIN_ROOT\}/}"
  [ -e "$PLUGIN_ROOT/$rel" ] || { error "missing plugin path referenced as $ref"; path_ok=0; }
done < <(grep -rhoE '\$\{CLAUDE_PLUGIN_ROOT\}/[A-Za-z0-9_./-]+' \
  "$PLUGIN_ROOT/agents" "$PLUGIN_ROOT/hooks" "$PLUGIN_ROOT/lib" \
  "$PLUGIN_ROOT/skills" "$PLUGIN_ROOT/scripts" "$PLUGIN_ROOT/docs" 2>/dev/null | sort -u)
[ "$path_ok" -eq 1 ] && pass "literal plugin-root references resolve"

echo "▸ gates + evidence contracts"
gate_ok=1
for file in "$PLUGIN_ROOT"/gates/*.sh; do
  [ "$(basename "$file")" = lib.sh ] && continue
  rel="${file#$PLUGIN_ROOT/}"
  grep -q 'gates/lib.sh\|/lib.sh"' "$file" || { error "$rel does not source the gate library"; gate_ok=0; }
  grep -q '^GATE_NAME=' "$file" || { error "$rel has no GATE_NAME"; gate_ok=0; }
  grep -q 'gate_result' "$file" || { error "$rel never emits a gate result"; gate_ok=0; }
done
grep -q 'declared_test_command' "$PLUGIN_ROOT/lib/record.sh" || { error "record.sh does not bind test commands"; gate_ok=0; }
grep -q 'fcntl.flock(fd, fcntl.LOCK_EX' "$PLUGIN_ROOT/lib/record.sh" || { error "record.sh has no append lock"; gate_ok=0; }
grep -q 'delivery plan is empty' "$PLUGIN_ROOT/gates/framed.sh" || { error "framed? does not require a delivery plan"; gate_ok=0; }
grep -q 'ca_design gate' "$PLUGIN_ROOT/gates/designed.sh" || { error "designed? does not recheck approval"; gate_ok=0; }
grep -q 'approve design --version' "$PLUGIN_ROOT/skills/general/implementation/SKILL.md" || { error "missing versioned chat review"; gate_ok=0; }
grep -q 'coding-agent/' "$PLUGIN_ROOT/gates/clean.sh" || { error "clean? does not block staged coordinator state"; gate_ok=0; }
grep -q 'ca_install_commit_gate' "$PLUGIN_ROOT/lib/ledger.sh" || { error "ledger.sh init does not install the pre-commit gate"; gate_ok=0; }
[ -x "$PLUGIN_ROOT/hooks/pre-commit.sh" ] || { error "hooks/pre-commit.sh missing or not executable"; gate_ok=0; }
grep -q 'ca commit .* -- <explicit paths>' "$PLUGIN_ROOT/agents/conductor.md" || { error "conductor lacks explicit attributable staging"; gate_ok=0; }
if grep -qE 'browser_(click|evaluate|fill_form)' "$PLUGIN_ROOT"/agents/*.md; then
  error "role exposes approval-capable browser tools"; gate_ok=0
fi
[ "$gate_ok" -eq 1 ] && pass "gate, evidence, design, and shared-workspace invariants present"

echo "▸ delegation + referenced skills"

if grep -q '^skills:' "$PLUGIN_ROOT"/agents/*.md; then
  error "agent prompts must load skills by task instead of preloading them"
else
  pass "worker prompts have no blanket skill preloads"
fi

python3 - "$PLUGIN_ROOT" <<'PYTHON' || error "delivery skill routing or packaging is incomplete"
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
entry = "./skills/general/delivery-pipeline"
hooks = json.loads((root / "hooks/hooks.json").read_text())["hooks"]
assert set(hooks) == {"SessionStart", "UserPromptSubmit", "PreToolUse", "Stop"}
assert "delivery.py" in hooks["UserPromptSubmit"][0]["hooks"][0]["command"]
assert "--stop" in hooks["Stop"][0]["hooks"][0]["command"]
claude = json.loads((root / ".claude-plugin/plugin.json").read_text())
codex = json.loads((root / ".codex-plugin/plugin.json").read_text())
marketplace = json.loads((root / ".claude-plugin/marketplace.json").read_text())
listing = marketplace["plugins"][0]
assert listing["description"] == claude["description"] == codex["description"]
routes = {"./skills/general/" + name for name in
          ("delivery-pipeline", "product-thinking", "software-design", "implementation", "testing")}
assert set(claude["skills"]) == routes and len(claude["skills"]) == len(routes)
assert codex["skills"] == "./skills/" and codex["mcpServers"] == "./.mcp.json"
conductor = (root / "agents/conductor.md").read_text()
assert "principles.md" in conductor and (root / "principles.md").stat().st_size > 0
assert "agents/conductor.md" in (root / entry / "SKILL.md").read_text()
intent = "skills/general/product-thinking/SKILL.md"
dependency = "skills/general/software-design/rules/dependencies.md"
assert (root / dependency).stat().st_size > 0
for role in ("conductor", "researcher"):
    assert dependency in (root / "agents" / (role + ".md")).read_text(), role
for route in routes:
    skill = root / route / "SKILL.md"
    assert skill.is_file(), skill
    assert skill.read_text().splitlines()[1] == "name: " + skill.parent.name, route
    assert str(skill.relative_to(root)) in conductor, route
    body = skill.read_text()
    if skill != root / intent:
        assert "${CLAUDE_PLUGIN_ROOT}/" + intent in body, route
    ref = ("${CLAUDE_SKILL_DIR}/rules/dependencies.md" if skill.parent.name == "software-design"
           else "${CLAUDE_PLUGIN_ROOT}/" + dependency)
    assert ref in body, route

delivery = root / entry
for name in ("dispatch.md", "releases.md", "steering.md"):
    rule = "rules/" + name
    assert ("${CLAUDE_SKILL_DIR}/" + rule) in (delivery / "SKILL.md").read_text()
    assert (delivery / rule).is_file() and ("skills/general/delivery-pipeline/" + rule) in conductor

for skill, name in (("software-design", "repositories.md"), ("implementation", "project-setup.md")):
    folder = root / "skills/general" / skill
    assert ("${CLAUDE_SKILL_DIR}/rules/" + name) in (folder / "SKILL.md").read_text()
    assert (folder / "rules" / name).stat().st_size > 0

design = root / "skills/general/software-design"
assert "${CLAUDE_SKILL_DIR}/rules/c4.md" in (design / "SKILL.md").read_text()
assert (design / "rules/c4.md").stat().st_size > 0

# Allow only the tools each delegate needs. In particular, the read-only roles
# have neither a shell nor a way to spawn a writer in Claude Code.
read = {"Read", "Grep", "Glob"}
for role, allowed in {
    "researcher": read | {"WebSearch", "WebFetch"},
    "worker": read | {"Write", "Edit", "Bash"},
    "reviewer": read,
}.items():
    path = f"agents/{role}.md"
    body = (root / path).read_text()
    assert path in conductor, path
    tools = next(line[7:] for line in body.split("---", 2)[1].splitlines() if line.startswith("tools: "))
    assert tools.startswith("[") and tools.endswith("]"), path
    assert {s.strip() for s in tools[1:-1].split(",")} == allowed, path
    for key in ("did", "changed_paths", "evidence_ids", "gate_status", "open_questions", "skipped_or_assumed"):
        assert key in body, (path, key)
PYTHON

echo "▸ documentation + retired terminology"
docs_ok=1
python3 - "$PLUGIN_ROOT" <<'PY' || docs_ok=0
import os, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
files = [root / n for n in ("README.md", "ARCHITECTURE.md", "AGENTS.md", "CONTRIBUTING.md",
                            "roadmap.md", "bench/README.md", "evals/README.md", "bench/RESULTS.md")]
files += sorted((root / "docs").rglob("*.md"))
prompts = [p for folder in ("agents", "skills") for p in (root / folder).rglob("*.md")]
old_review = re.compile(r"design-review(?:-server\.py|\.sh|\.html)|approval\s+screens?\b|#77-design-review-surface", re.I)
bad = []
for path in files + prompts:
    if path.is_file() and old_review.search(path.read_text(encoding="utf-8")):
        bad.append(f"{path.relative_to(root)} references the retired design review app")
for path in files:
    if not path.is_file():
        bad.append(f"Missing {path.relative_to(root)}")
        continue
    text = path.read_text(encoding="utf-8")
    if re.search(r"coding-agent v[45]|\bv[45] runtime\b|/v5/|`v5/|protocols/|checks/", text):
        bad.append(f"{path.relative_to(root)} references a retired runtime")
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
        if target.startswith(("http://", "https://", "#")) or "<" in target:
            continue
        dest = target.split("#", 1)[0]
        if dest and not (path.parent / dest).resolve().exists():
            bad.append(f"{path.relative_to(root)} -> {target}")
# Use the same Python runtime on both CI platforms, including hosts without ripgrep.
retired = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/(?:v5|protocols|checks)/|\$EV_PLUGIN_ROOT/v5/|\{\{PLUGIN_ROOT\}\}/v5/")
for folder in ("agents", "gates", "hooks", "lib", "skills", "evals", "scripts"):
    for directory, children, names in os.walk(root / folder):
        children[:] = [d for d in children if d not in ("results", "__pycache__")]
        for name in names:
            path = pathlib.Path(directory) / name
            if not path.is_symlink() and path.is_file() and name != "validate.sh":
                if retired.search(path.read_text(errors="replace")):
                    bad.append(f"{path.relative_to(root)} references a retired path")
if bad:
    print("\n".join(bad), file=sys.stderr)
    raise SystemExit(1)
PY
if [ "$docs_ok" -eq 1 ]; then
  pass "canonical docs link cleanly and sources use current runtime paths"
else
  error "documentation or runtime references need attention"
fi

echo "▸ runtime helpers + skill freshness"
# Syntax checks should also work when the host's bytecode cache is read-only.
for helper in design.py delivery.py commit-paths.py research.py goals.py release.py \
              dependency_guard.py deps.py deps-host.py deps_inputs.py deps_sandbox.py; do
  python3 -c 'import pathlib, sys; p = pathlib.Path(sys.argv[1]); compile(p.read_bytes(), str(p), "exec")' "$PLUGIN_ROOT/scripts/$helper" \
    && pass "$helper compiles" || error "$helper does not compile"
done
if "$PLUGIN_ROOT/scripts/validate-skill-freshness.sh" >/dev/null; then
  pass "version-sensitive skill guidance is current"
else
  error "version-sensitive skill guidance is stale"
fi

echo
if [ "$errors" -eq 0 ]; then
  echo "PASSED"
  exit 0
fi
printf 'FAILED (%s error%s)\n' "$errors" "$([ "$errors" -eq 1 ] && echo '' || echo 's')"
exit 1
