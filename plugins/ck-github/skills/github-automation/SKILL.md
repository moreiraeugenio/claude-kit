---
name: github-automation
description: "Use before creating, changing, renaming, deleting, enabling, disabling or running ANY GitHub Actions workflow (.github/workflows/), custom action (.github/actions/) or Dependabot config, including CI/CD, release, deploy and scheduled jobs. Nothing is added or changed without the user's explicit approval, and every workflow's triggers (when it runs) are approved in the committed .claude/github-automation.json."
---

# GitHub automation: nothing runs without the user's approval

GitHub automation runs code, spends Actions minutes and can deploy or publish on its own. In a project with this plugin, **you never add or change it on your own initiative**, and the user decides **when every workflow runs**.

## Rules

1. **Don't propose automation the user didn't ask for.** Don't add a workflow because it "would be good practice". If you think one would help, say so in one line and wait.
2. **Every workflow must be in the approved list** `.claude/github-automation.json` (committed, at the repo root), with its exact `on:` block:

   ```json
   {
     "workflows": {
       ".github/workflows/ci.yml": {
         "summary": "Runs lint and tests. Only when someone clicks Run workflow in GitHub.",
         "on": "workflow_dispatch:"
       },
       ".github/workflows/deploy.yml": {
         "summary": "Deploys to production automatically on every push to main.",
         "on": "push:\n  branches: [main]"
       }
     }
   }
   ```

   `on` is the workflow's top-level `on:` block as YAML text (the value after `on:` plus its indented lines, dedented, without comments). It covers the events and their filters (branches, paths, cron times, input fields). `summary` is one plain-words line on what it does and when it runs.
3. **New workflows are manual-only by default**: `on: workflow_dispatch:`. Automatic triggers (`push`, `pull_request`, `pull_request_target`, `schedule`, `release`, `workflow_run`, and so on) are added only when the user explicitly picks them.
4. **Custom actions (`.github/actions/`) and Dependabot (`.github/dependabot.yml`)** aren't listed, but every change to them needs the user's approval, the same as below. What goes in `dependabot.yml` is in the `dependabot` skill: read it first.

## Adding or changing a workflow

1. **Explain before writing.** In plain words, give the user:
   - **What it does**: the jobs and their main steps, and anything it deploys, publishes, comments on or pushes.
   - **When it runs**: each trigger in plain words ("only when you click Run workflow", "on every push to main", "every day at 03:00 UTC", "on every pull request, including from forks"). For an edit, say what changes compared with now.
   - **What it can touch**: `permissions:` (default to `contents: read` and add only what's needed), the secrets and environments it uses, and third-party actions (pin them to a version).
2. **Ask about triggers** with AskUserQuestion if the user hasn't said when it should run. `Manual only (Recommended)` comes first, then the automatic options that fit (on push to main, on pull requests, on a schedule, and so on).
3. **Record the approval**: add or update the workflow's entry in `.claude/github-automation.json` (`summary` + exact `on`). This change always brings up a permission prompt, and the user clicking approve on it **is** the approval. Never try to get around that prompt.
4. **Write the workflow file.** The ck-github hook allows it only if the file's `on:` block matches the approved one exactly. If it's denied, the reason shows the `on` block it found: fix the entry (that goes through the user's approval again) or fix the file, but never change triggers the user didn't approve.
5. Changes that keep the same triggers (steps, versions) don't need a new list entry, but still tell the user, and **ask first** if they widen `permissions:`, add secrets or environments, or add deploy or publish steps.

## Deleting, renaming, running

- **Delete or rename** a workflow only when the user asks. Update `.claude/github-automation.json` the same way (remove or rename the entry).
- **Run, enable or disable** workflows (`gh workflow run|enable|disable`, `gh run rerun`, `gh api .../actions/...`) only when the user asks. The hook prompts for these too.

## Setup in a project

If `.claude/github-automation.json` is missing and the project has workflows, don't record them on your own. Run `/ck-github:sync`: it lists them and the user approves or changes each one. If there are no workflows, the file is created with the first approved one.

## The guard (what the hook enforces)

The plugin's PreToolUse hook (needs `python3`):

- Denies a Write or Edit to `.github/workflows/*.yml|yaml` unless the file is listed and its `on:` block matches.
- Always asks the user before changes to `.claude/github-automation.json`, `.github/actions/**`, `.github/dependabot.yml` and other files in `.github/workflows/`.
- Asks before Bash commands that may change those paths, before the `gh` commands above, and before anything that would turn ck-github off (in `.claude/settings*.json` or with `claude plugin disable|uninstall`).

It's a guard against mistakes, not a security boundary. Follow the rules even where the hook wouldn't catch something.
