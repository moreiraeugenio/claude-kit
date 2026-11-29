#!/usr/bin/env python3
"""ck-github PreToolUse guard: no GitHub automation without the user's approval.

- .github/workflows/*.yml|yaml: a Write/Edit is allowed only when the file is
  listed in .claude/github-automation.json and its `on:` block matches the
  approved one exactly. Otherwise it is denied, with the triggers it found.
- .claude/github-automation.json (the approved list): every change asks the
  user, so clicking approve on that prompt is the approval itself.
- .github/actions/**, .github/dependabot.yml, other files under
  .github/workflows/: every change asks the user.
- .claude/settings*.json: asks if the change would turn ck-github off.
- Bash: asks when a command could change any of the above, or runs
  `gh workflow run|enable|disable`, `gh run rerun`, `gh api .../actions/...`,
  or disables/uninstalls ck-github.

Best effort, not a security boundary: it keeps Claude from adding or changing
automation without asking, it can't stop a determined bypass.
"""
import json
import os
import re
import sys

MANIFEST = ".claude/github-automation.json"
SKILL = "the ck-github:github-automation skill"

WORKFLOW = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
OTHER = re.compile(r"^\.github/(workflows/|actions/|dependabot\.ya?ml$)")
SETTINGS = re.compile(r"^\.claude/settings(\.local)?\.json$")
ENABLED = re.compile(r'"ck-github@claude-kit"\s*:\s*true')

ON_KEY = re.compile(r"""^(?:on|"on"|'on'|true)\s*:(.*)$""")
COMMENT = re.compile(r"\s+#.*$")

BASH_GH = re.compile(
    r"\bgh\s+(workflow\s+(run|enable|disable)\b|run\s+rerun\b|api\b.*\bactions/)"
)
BASH_PLUGIN = re.compile(r"\bclaude\s+plugin\s+(disable|uninstall|remove)\b.*ck-github")
BASH_PATH = re.compile(
    r"""(^|[\s'"=/(])\.github($|[\s'"/;&|)])|dependabot\.ya?ml|github-automation\.json|\.claude/settings(\.local)?\.json"""
)
BASH_WRITE = re.compile(
    r"(^|[\s;&|(`])(rm|rmdir|mv|cp|tee|touch|ln|install|truncate|dd|sed|perl|awk|"
    r"python3?|node|ruby|patch|rsync|unzip|tar|jq)\b"
    r"|(?<![0-9&>])>(?!&|\s*/dev/null)"
    r"|\bgit\s+(rm|mv|checkout|restore|apply|am|reset|stash|revert|cherry-pick)\b"
)


def decide(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": "ck-github: " + reason,
    }}))
    sys.exit(0)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def proposed(tool, inp, path):
    """The file content after this tool call, or None if it can't be worked out."""
    if tool == "Write":
        return inp.get("content", "")
    text = read(path)
    if text is None:
        return None
    edits = inp.get("edits") if tool == "MultiEdit" else [inp]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if old not in text:
            return None
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def normalize(lines):
    """Drop blank and comment lines, strip trailing comments and spaces, dedent."""
    kept = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        kept.append(COMMENT.sub("", line).rstrip())
    indent = min((len(l) - len(l.lstrip()) for l in kept), default=0)
    return "\n".join(l[indent:] for l in kept)


def on_block(text):
    """The workflow's top-level `on:` block, normalized; None if there is none."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = ON_KEY.match(line)
        if not m:
            continue
        inline = COMMENT.sub("", m.group(1)).strip()
        body = []
        for nxt in lines[i + 1:]:
            if nxt.strip() and not nxt.lstrip().startswith("#") \
                    and not nxt[0].isspace() and not nxt.startswith("-"):
                break
            body.append(nxt)
        block = normalize(body)
        return "\n".join(p for p in (inline, block) if p)
    return None


def split(path):
    """(repo root, path relative to it) for paths under .github/ or .claude/."""
    for marker in ("/.github/", "/.claude/"):
        i = path.rfind(marker)
        if i != -1:
            return path[:i], path[i + 1:]
    return None, None


def check_file(tool, inp, cwd):
    path = inp.get("file_path") or ""
    if not path:
        return
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    path = os.path.normpath(path).replace("\\", "/")
    root, rel = split(path)
    if rel is None:
        return

    if rel == MANIFEST:
        decide("ask", "this changes the approved list of GitHub automation. Approve only if "
                      "you agree with every workflow and trigger (`on:`) in it.")

    if SETTINGS.match(rel):
        current = read(path) or ""
        if ENABLED.search(current):
            new = proposed(tool, inp, path)
            if new is None or not ENABLED.search(new):
                decide("ask", "this change would turn off ck-github, the guard on GitHub automation.")
        return

    if WORKFLOW.match(rel):
        new = proposed(tool, inp, path)
        if new is None:
            decide("ask", f"couldn't work out the result of this change to {rel}, so it needs your approval.")
        got = on_block(new)
        shown = got if got is not None else "(no `on:` block)"
        raw = read(os.path.join(root, MANIFEST))
        if raw is None:
            entry = None
        else:
            try:
                entry = (json.loads(raw).get("workflows") or {}).get(rel)
            except (ValueError, AttributeError):
                decide("deny", f"{MANIFEST} isn't valid JSON. Fix it (the user approves that change) before touching {rel}.")
        if entry is None:
            decide("deny", f"{rel} isn't an approved workflow. Follow {SKILL}: tell the user in plain words "
                           f"what it does and when it runs, then add it to {MANIFEST} (the user approves that "
                           f"change in a permission prompt) with \"on\" set exactly to:\n{shown}")
        want = normalize(str(entry.get("on", "")).splitlines())
        if got != want:
            decide("deny", f"the triggers of {rel} would change from the approved ones. Follow {SKILL}: "
                           f"tell the user what changes about when it runs, then update its \"on\" in {MANIFEST} "
                           f"(the user approves that change) to exactly:\n{shown}\nApproved now:\n{want or '(none)'}")
        return  # approved triggers: let the normal permission flow handle it

    if OTHER.match(rel):
        decide("ask", f"{rel} is GitHub automation (custom action, Dependabot or workflow file). "
                      f"Approve only if you want this change.")


def check_bash(cmd):
    if BASH_GH.search(cmd):
        decide("ask", "this runs, enables, disables or changes GitHub Actions through gh.")
    if BASH_PLUGIN.search(cmd):
        decide("ask", "this turns off ck-github, the guard on GitHub automation.")
    if BASH_PATH.search(cmd) and BASH_WRITE.search(cmd):
        decide("ask", "this command may change GitHub automation (.github/), its approved list or "
                      "the plugin settings. Approve only if you want that change.")


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    tool = data.get("tool_name")
    inp = data.get("tool_input") or {}
    if tool == "Bash":
        check_bash(inp.get("command", ""))
    elif tool in ("Write", "Edit", "MultiEdit"):
        check_file(tool, inp, data.get("cwd") or os.getcwd())


if __name__ == "__main__":
    main()
