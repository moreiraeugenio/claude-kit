---
description: Review the project's GitHub automation (workflows, custom actions, Dependabot config and security updates) against the latest github plugin rules and have every workflow and its triggers explicitly approved.
argument-hint: "[optional focus, e.g. a single workflow file]"
---

Bring this whole project in line with the claude-kit `ck-github` plugin, using its latest version. Works without the `ck` plugin. To sync against several plugins at once, use `/ck:sync` instead.

## 1. Read the rules

1. Refresh the marketplace: `claude plugin marketplace update claude-kit`. If that fails (marketplace not added here, offline), go on.
2. List all of the plugin's skills, agents, commands and hooks, and read each one in full (SKILL.md, agent and command files, hook scripts), except this `sync` command. Read the latest version: the local marketplace copy at `~/.claude/plugins/marketplaces/claude-kit/plugins/ck-github/`, or https://github.com/moreiraeugenio/claude-kit/tree/main/plugins/ck-github if that's missing.
3. Compare the latest `version` (its `.claude-plugin/plugin.json`) with the installed one (`claude plugin list --json`, the `ck-github@claude-kit` entry for this project or user scope). Check whether `.claude/settings.json` has `"ck-github@claude-kit": true` under `enabledPlugins`.

## 2. Review, then approve

Focus, if I gave one: $ARGUMENTS

1. Find all GitHub automation: every file in `.github/workflows/`, `.github/actions/` and `.github/dependabot.yml`. Read `.claude/github-automation.json` if it exists.
2. Show me one findings list, before changing anything. For each workflow, give:
   - the file, what it does and **when it runs** in plain words (each trigger, branches, cron times), its `permissions:`, the secrets and environments it uses, and unpinned third-party actions;
   - its status: **approved** (listed, `on:` matches), **not approved** (not listed), **triggers changed** (listed, `on:` differs: show both), or **stale entry** (listed, file gone).

   Also list custom actions (they need no entry, just tell me what they do).

   For Dependabot, follow "Reviewing an existing repo" in the `dependabot` skill: tell me when it runs, each difference from the standard with the fix you propose, and whether alerts and security updates are on. If the repo has dependencies but no `dependabot.yml`, that's a finding too.

   If there's no automation, no list and nothing for Dependabot to update, say so and stop here.
3. Ask me about each workflow that isn't approved or whose triggers changed, with AskUserQuestion (up to 4 per call). The options are: `Approve as is`, `Make it manual only` (switch `on:` to `workflow_dispatch:`), `Change triggers` (I'll describe them), `Delete it`. For stale entries, ask whether to remove them. For Dependabot, show me the resulting `dependabot.yml` and ask whether to apply it, and ask separately whether to turn on the security settings that are off.
4. Apply my answers: update `.claude/github-automation.json` (`summary` + exact `on` per workflow, as the skill says; each change brings up a permission prompt for me) and then the workflow files. Never approve, change or delete anything I didn't pick.

## 3. Finish

1. Summarise what's approved now and when each workflow runs, what changed in Dependabot, and anything you left alone.
2. If the installed version is older than the latest, tell me to run `claude plugin update ck-github@claude-kit` and then `/reload-plugins`. If the plugin isn't enabled in `.claude/settings.json`, say so and offer to enable it (or run `/ck:setup`).
3. Don't commit during the review. At the end, commit and push the way the project's git workflow says (the ck-git plugin's `.claude/git-workflow.json`, if present). Otherwise ask me first.
