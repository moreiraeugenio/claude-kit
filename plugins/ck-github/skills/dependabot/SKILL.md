---
name: dependabot
description: "Use before creating, changing or reviewing a Dependabot config (.github/dependabot.yml), when adding or removing a package manifest or Dockerfile in a repo that has one, and whenever the user mentions Dependabot, dependency bump PRs, too many update PRs, or Dependabot alerts and security updates. Sets the standard: weekly, one grouped PR per ecosystem for minor and patch, majors in their own PR, security updates turned on."
---

# Dependabot: one PR per ecosystem, majors apart, security on

Dependabot opens one pull request per dependency unless told otherwise. This is the standard config for every GitHub repo, so updates arrive as a few pull requests a week that can really be reviewed.

`.github/dependabot.yml` is GitHub automation: show the user the config and get their approval before writing it (the ck-github hook also prompts). Create one only when the user asks for it, when `/ck-github:sync` finds it missing and the user picks it, or when another plugin they enabled requires it.

## Rules

1. **One entry per ecosystem in use, one grouped PR each.** List every ecosystem the repo really has. Never combine ecosystems with `multi-ecosystem-groups`: one broken update would hold back all the others.
2. **Minor and patch together** in a group named `<ecosystem>-minor-and-patch`.
3. **Majors in individual PRs**, because each needs its own review. They match no group, so this needs no config. Two exceptions go in a group with majors included:
   - **GitHub Actions**: all actions, all levels, in one `github-actions` group.
   - **Deploy CLIs** (`vercel`, `@railway/cli` and similar tools the repo only runs, never imports): a `deploy-clis` group, listed **before** the minor and patch group, since a dependency joins the first group it matches. They release majors so often that individual PRs only pile up.
4. **Several folders, one entry.** Use `directories:` with every folder that has its own manifest and lockfile, not one entry per folder: the group then covers them all in one PR. A workspace (pnpm, npm, Gradle multi-project) with a single lockfile is only its root folder. Don't add `group-by: dependency-name`: it goes back to one PR per dependency.
5. **Weekly.** Leave `cooldown` out: Dependabot already waits 3 days after a release, and security updates skip that wait.
6. **Every exception has a comment saying why**: an `ignore`, an ecosystem left out on purpose, a dependency kept out of its group. Never remove an existing commented exception to match this standard. If its reason looks outdated, ask.
7. **No auto-merge** unless the user asks for it. That needs a workflow, which goes through the `github-automation` skill.

## Config

Keep only the ecosystems the repo has, and drop `deploy-clis` if there are none:

```yaml
# .github/dependabot.yml
version: 2
updates:
  # All actions in one PR, majors included.
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
    groups:
      github-actions:
        patterns:
          - "*"

  # Minor and patch in one PR; each major gets its own.
  - package-ecosystem: npm
    directories:
      - /
      - /front
    schedule:
      interval: weekly
    groups:
      # Tools we only run, with very frequent majors: majors included.
      deploy-clis:
        patterns:
          - vercel
          - "@railway/cli"
      npm-minor-and-patch:
        update-types:
          - minor
          - patch

  - package-ecosystem: docker
    directories:
      - /infra/images/database
      - /api
    schedule:
      interval: weekly
    groups:
      docker-minor-and-patch:
        update-types:
          - minor
          - patch
    ignore:
      # A new image major is a planned migration, never an automatic PR.
      - dependency-name: "*"
        update-types:
          - version-update:semver-major
```

- `package-ecosystem` values: `npm` (also for pnpm and yarn), `bun`, `gradle`, `maven`, `gomod`, `pip` (also for poetry), `uv`, `cargo`, `docker`, `docker-compose`, `opentofu`, `terraform`, `github-actions`. For anything else, check the [options reference](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference), not memory.
- `github-actions` always uses `directory: /`, which covers `.github/workflows/`. Custom actions in `.github/actions/<name>/` have their own `action.yml`: use `directories: [/, /.github/actions/*]`.
- At most 5 version PRs stay open per entry. If majors fill that up, deal with the old ones before raising `open-pull-requests-limit`.
- Keep a repo's existing `commit-message` settings (for example when release-please reads the prefixes) and any dependency kept out of a group for the changelog.

### Images pinned in more than one place

Dependabot can't keep one tag in sync across Dockerfiles, compose files, workflows and tests, and merging its PR doesn't deploy anything. When a database image is pinned in several places, or its deploy is manual and easy to forget, `main` ends up claiming a version that production doesn't run. In that case ask the user whether to leave that image out. If so, use an `ignore` for it (or leave the ecosystem out), with a comment listing every place to change by hand.

## Security updates

`dependabot.yml` doesn't turn these on: they are repository settings, off in many repos. Without them, nobody hears about a known vulnerability until the next weekly bump, if at all. Check both (read-only):

```bash
gh api "repos/{owner}/{repo}/vulnerability-alerts" --silent && echo "alerts on"   # HTTP 404: off (or no admin access)
gh api "repos/{owner}/{repo}/automated-security-fixes"                            # {"enabled":true,...}: on
```

If either is off, tell the user and **ask before turning it on**: it can open up to 10 pull requests right away. Alerts come first, since security updates depend on them:

```bash
gh api -X PUT "repos/{owner}/{repo}/vulnerability-alerts"
gh api -X PUT "repos/{owner}/{repo}/automated-security-fixes"
```

Security PRs ignore the schedule and the cooldown. They stay individual on purpose, so an urgent fix never waits for an unrelated one. If the user wants them together, add a group with `applies-to: security-updates` and `patterns: ["*"]` to the entry.

## Reviewing an existing repo

1. Find what the repo has, and compare it with the entries:

   ```bash
   git ls-files | grep -E '(^|/)(package\.json|pnpm-lock\.yaml|package-lock\.json|yarn\.lock|bun\.lockb?|build\.gradle(\.kts)?|settings\.gradle(\.kts)?|pom\.xml|go\.mod|pyproject\.toml|requirements[^/]*\.txt|uv\.lock|Cargo\.toml|[^/]*Dockerfile[^/]*|(docker-)?compose[^/]*\.ya?ml|[^/]*\.tofu|[^/]*\.tf|action\.ya?ml)$|^\.github/workflows/'
   ```

2. Report: missing ecosystems or folders, entries for folders that no longer exist, several entries of one ecosystem that could be one, missing groups, exceptions without a reason, and security settings that are off.
3. Apply only what the user approves. Changing groups makes Dependabot close some open PRs and open new ones: say so first.
4. After the push, check **Insights > Dependency graph > Dependabot** on GitHub for config errors, or ask the user to.

## Handling the PRs

- A grouped PR fails because of one dependency: comment `@dependabot ignore <dependency> major version` (or `minor version`, `patch version`) and Dependabot closes it. That ignore is stored on GitHub, invisible in the repo, so prefer a commented `ignore` in `dependabot.yml` when it should last.
- `@dependabot rebase` updates the PR, `@dependabot recreate` rebuilds it and drops manual edits.
- Comment on, merge or close these PRs only when the user asks.
