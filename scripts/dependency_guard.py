"""Fast feedback on direct installs. Host isolation covers implicit and indirect fetches."""
import json
import re
import shlex
import sys

DEPENDENCIES = ("Direct package installs and downloads are blocked. Use ca deps request "
                "and have the host installer verify and prepare the dependencies.")
EVIDENCE = ("evidence.jsonl is append-only and written only by record.sh. "
            "Read it with cat/grep/jq/tail.")
# Only inspect verbs in command position, never arbitrary text passed to grep, echo, etc.
ACTIONS = {}
for managers, verbs in (
    ("npm pnpm yarn bun", "i in ins inst insta instal install ci ic add a update up upgrade upgrade-interactive "
                         "install-test it install-ci-test cit dlx x create rebuild link fetch import"),
    ("corepack", "enable install prepare pack up use"),
    ("pip pipx uv poetry pdm pipenv rye hatch conda mamba micromamba", "install add inject update upgrade "
                         "upgrade-all sync download lock wheel create"),
    ("cargo", "install add fetch update vendor generate generate-lockfile"),
    ("go", "install get download tidy vendor sync"),
    ("gem bundle bundler composer", "install i update add require create-project lock"),
    ("dotnet nuget", "install add update restore"),
    ("mix", "deps.get deps.update local.hex local.rebar archive.install"),
    ("swift", "resolve update add-dependency"),
    ("dart flutter", "get add upgrade activate"),
    ("deno", "install add cache"),
    ("brew apt apt-get dnf yum zypper apk pacman snap winget choco scoop port", "add install reinstall "
                         "upgrade download fetch tap bundle"),
    ("helm", "install upgrade pull fetch build update add"),
    ("terraform tofu", "init get"),
    ("pod carthage", "install bootstrap update"),
    ("lein", "deps"),
):
    for manager in managers.split():
        ACTIONS[manager] = set(verbs.split())

SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "fish", "pwsh", "powershell", "cmd"}
WRAPPERS = {"command", "exec", "env", "sudo", "time", "nice", "nohup", "xargs",
            "if", "then", "else", "elif", "while", "until", "do", "!", "{", "try"}
GROUPS = {"uv": {"pip", "tool", "python"}, "go": {"mod", "work"}, "dotnet": {"tool", "package"},
          "yarn": {"global", "config"}, "pnpm": {"env"}, "npm": {"cache"}, "swift": {"package"},
          "dart": {"pub", "global"}, "flutter": {"pub", "global", "packages"}, "helm": {"dependency", "repo"},
          "composer": {"global"}, "docker": {"image", "container", "compose", "buildx"}}
OPTIONS = {"--prefix", "--filter", "--file", "--cwd", "--directory", "-c", "--workspace", "-w",
           "--project", "--python", "--root", "--path", "--registry", "--index-url", "--config",
           "--timeout", "--retries", "--proxy", "--userconfig", "--globalconfig", "--trusted-host", "--log",
           "-u", "--user", "--name", "--cache-dir", "--package", "--location", "--config-file"}
SHORT = {"docker": {"-f", "-p"}, "xargs": {"-n", "-i", "-p"}, "nice": {"-n"}, "helm": {"-n"}}


def verb(name, args):
    """Skip common global options and their values."""
    while args and args[0].startswith("-"):
        args = args[2 if args[0] in OPTIONS or args[0] in SHORT.get(name, ()) else 1:]
    return (args[0], args[1:]) if args else ("", [])


def blocked(words, depth):
    args = [w.lower() for w in words]
    while args:
        word, *args = args
        if re.match(r"^[a-z_]\w*=", word):
            continue
        name = re.sub(r"\.(exe|cmd|bat)$", "", word.rsplit("/", 1)[-1])
        if name in WRAPPERS:
            binary, rest = verb(name, args)
            args = [binary] + rest if binary else []
        elif name == "timeout":
            args = args[1:]
        elif name == "eval":
            return unsafe(" ".join(args), depth + 1)
        elif re.fullmatch(r"(?:python|py|pypy)[\d.]*", name):
            if any(arg.rsplit("/", 1)[-1] == "deps-host.py" for arg in args):
                return True
            if "-m" in args:
                args = args[args.index("-m") + 1:]
            elif args and args[0].startswith("-m") and len(args[0]) > 2:
                args = [args[0][2:], *args[1:]]
            else:
                return False
        elif name == "php" and args and args[0].rsplit("/", 1)[-1] in {"composer", "composer.phar"}:
            args = ["composer", *args[1:]]
        else:
            break
    else:
        return False
    if name in SHELLS:
        for i, arg in enumerate(args[:-1]):
            if arg in ("-command", "/c") or re.fullmatch(r"-[a-z]*c[a-z]*", arg):
                return unsafe(args[i + 1], depth + 1)
        return False
    if args in (["--version"], ["--help"], ["-h"]):
        return False
    if name in {"deps-host.py", "npx", "bunx", "pnpx", "uvx", "pip-run", "wget", "wget2",
                "invoke-webrequest", "iwr", "install-module", "install-package", "install-psresource"}:
        return True
    if name == "curl":
        urls = [a for a in args if "://" in a]
        if "--head" in args or any(re.match(r"^-[a-zA-Z]*I", a) for a in words):
            return False
        return not urls or any(not re.match(r"^https?://(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/]|$)", a)
                               and not re.search(r"/(?:healthz?|readyz?|status)(?:\?|$)", a) for a in urls)
    if re.fullmatch(r"pip[\d.]*", name):
        name = "pip"
    if name in {"podman", "nerdctl", "docker-compose"}:
        name = "docker"
    if name == "pacman":
        return any(re.fullmatch(r"-s[yu]*", a) for a in args)
    if name == "cargo" and args and args[0].startswith("+"):
        args = args[1:]
    action, rest = verb(name, args)
    while action in GROUPS.get(name, ()):
        action, rest = verb(name, rest)
    if name == "docker":
        return action in {"pull", "build"} or (action in {"run", "create", "up"}
                                                and "--pull=never" not in rest)
    if name == "git":
        return action == "clone" or (action in {"fetch", "pull", "submodule"} and
                                     any("://" in a or a.startswith("git@") for a in rest))
    if name == "go" and action == "run":
        return any("@" in a for a in rest)
    if name == "deno" and action == "run":
        return any(a.startswith(("https:", "http:", "npm:", "jsr:")) for a in rest)
    if name == "corepack" and action.split("@")[0] in {"npm", "pnpm", "yarn"}:
        return "@" in action or blocked([action, *rest], depth)
    if name == "npm":
        return (action in ACTIONS[name] or action == "exec" or (action == "audit" and "fix" in rest)
                or (action == "init" and any(not a.startswith("-") for a in rest)))
    if name == "yarn" and action == "set":
        return "version" in rest
    if name in {"yarn", "bundle", "bundler"} and not action:
        return True
    if name in {"yarn", "pnpm"} and action == "workspace":
        action, rest = verb(name, rest[1:])
    if name == "uv" and action == "run" and ("--no-sync" not in rest or any(a.startswith("--with") for a in rest)):
        return True
    if (name in {"uv", "pipx", "poetry", "pipenv", "pdm", "bundle"} and action in {"run", "exec"}
            or name in {"pnpm", "yarn"} and action == "exec"):
        return name == "pipx" or depth >= 8 or blocked([a for a in rest if a != "--no-sync"], depth + 1)
    if name in {"mvn", "mvnw"}:
        return any(re.search(r"dependency(?:-plugin:[^:]+)?:(get|resolve|go-offline)$", a) for a in args)
    if name in {"r", "rscript", "julia"} and "-e" in args:
        return any(re.search(r"(?:install\.packages|install_github|pkg\.(?:add|instantiate))\s*\(", a)
                   for a in args)
    return action in ACTIONS.get(name, ())


def unsafe(command, depth=0):
    if depth > 8:
        return True
    command = re.sub(r"(?m)^[ \t]*#[^\n]*", "", command.replace("\\\n", ""))
    # A quoted here-document sent to cat/tee is data, common in docs edits.
    command = re.sub(r"(?ms)^([ \t]*(?:cat|tee)\b[^\n]*?<<\s*['\"](\w+)['\"][^\n]*\n).*?^\2$",
                     r"\1", command)
    # Command substitution can also execute inside double-quoted arguments.
    for match in re.finditer(r"'[^']*'|\$\(([^()]*)\)|\x60([^\x60]+)\x60", command):
        nested = match[1] or match[2]
        if nested and unsafe(nested, depth + 1):
            return True
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";|&()<>\n\x60")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    words = []
    redirect = False
    try:
        for token in lexer:
            if re.fullmatch(r"[<>]+&?", token):
                redirect = True
                if words and words[-1].isdigit():
                    words.pop()
            elif re.fullmatch(r"[;|&()\n\x60<>]+", token):
                if blocked(words, depth):
                    return True
                # shlex groups punctuation, including a newline followed by a redirect.
                redirect = token.endswith((">", "<"))
                words = []
            elif redirect:
                redirect = False
            else:
                words.append(token)
    except ValueError:
        # Malformed quoting cannot be interpreted reliably.
        return True
    return blocked(words, depth)


def hook_reason(event):
    tool, data = event.get("tool_name"), event.get("tool_input", {})
    if tool in {"Edit", "Write", "MultiEdit", "NotebookEdit"}:
        path = data.get("file_path") or data.get("notebook_path", "")
        if "evidence.jsonl" in path:
            return EVIDENCE
    if tool == "apply_patch":
        if re.search(r"(?m)^\*\*\* (?:Add File|Update File|Delete File|Move to): .*evidence\.jsonl",
                     data.get("command", "")):
            return EVIDENCE
    if tool in {"Bash", "exec_command", "shell", "shell_command"}:
        command = data.get("command") or data.get("cmd", "")
        if "evidence.jsonl" in command:
            cleaned = re.sub(r"\d*>&\d+|\d*>+\s*/dev/null", "", command)
            if re.search(r">|\btee\b|\bsed\s+(-[A-Za-z]*i|--in-place)|\bperl\s+-[A-Za-z]*i|"
                         r"\b(cp|mv|rm|truncate|dd|install|ln|rsync)\b|\.write\(|write_text|write_bytes|"
                         r"""appendFile|writeFile|File\.(write|open)|open\([^)]*,\s*["'][wax+]""", cleaned):
                return EVIDENCE
        if unsafe(command):
            return DEPENDENCIES
    return None


if __name__ == "__main__":
    if sys.argv[1:] == ["hook"]:
        reason = hook_reason(json.load(sys.stdin))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                         "permissionDecision": "deny", "permissionDecisionReason": reason}} if reason else {}))
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        if unsafe(sys.argv[2]):
            print(DEPENDENCIES, file=sys.stderr)
            sys.exit(2)
    else:
        sys.exit("usage: dependency_guard.py hook | check <command>")
