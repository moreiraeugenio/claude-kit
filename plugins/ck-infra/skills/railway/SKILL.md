---
name: railway
description: "Use for ANY Railway work: creating, configuring or deploying Railway projects, services, databases (Postgres, MySQL, Redis, Mongo), volumes, buckets, domains or variables; running the railway CLI; writing infra/railway/railway.ts (or an old .railway/railway.ts, railway.json or railway.toml); or reviewing Railway setup."
---

# Railway: IaC + CLI deploys + Dockerfiles + generic names

Apply these rules to every Railway task, even if the user did not mention them. If the project already breaks a rule, fix it in what you touch and list the rest in one line at the end.

## 1. The rules

| Do | Never |
|---|---|
| Describe infrastructure with Railway IaC in `infra/railway/` (one file per service, section 3) and apply with `pnpm apply` | `railway.json` / `railway.toml`, a `.railway/` folder (old layout: migrate it, section 4a), or creating/configuring services by hand in the dashboard |
| Keep only Railway resources in Railway IaC; everything outside Railway (DNS, other clouds, SaaS) goes in OpenTofu in `infra/tofu/` (the `tofu` skill) | Managing a Railway resource from OpenTofu (the community Railway provider), or the same resource from two tools |
| Deploy code with `railway up` from the CLI | Link a GitHub repo: no `github()` source, no `source: { repo }`, no `railway service source connect`, no "Deploy from GitHub repo" in the dashboard |
| Build every service, databases included, from a `Dockerfile` in the repo (`builder: "DOCKERFILE"`) | Railway templates or managed database helpers: `railway deploy` (templates), `railway add --database`, `template()`, `postgres()`, `mysql()`, `redis()`, `mongo()`, `database()`; Nixpacks / Railpack / auto-detected builds |
| Name the Railway project exactly like the git repo: repo `contention` → project `contention` | A random generated name (`fluffy-cat`, `resourceful-joy`), or a name that differs from the repo |
| Name services and volumes by role: `database`, `database-data` | Names with the product, project, vendor or technology: `myapp-api`, `postgres`, `Postgres-xyz1`, `redis`, `pg-volume` |
| Ask the user to confirm the vCPU and memory of **every** service before writing, applying or changing them; suggest values with the reason, and wait for the answer (section 5a) | Choosing vCPU or memory yourself, even the minimum, even inside a larger plan the user approved; leaving limits unset (the plan maximum) |
| Give every volume the smallest size (`SMALLEST_VOLUME`, section 5); go higher only when required (section 5a) | Sizing up "just in case" |
| Size through `limits(cpu, memoryGB)` and `volumeSize(gb)`, in whole GB or the half GB of memory the user chose (section 5a) | Raw `memoryBytes` / `sizeMB` values, or MB amounts (`500`) |
| Name environments `prd`, always, and `dev` (development) or `hml` (homologation) only when the project needs them (section 2a) | Railway's default `production`, `staging`, or any other spelling; creating `dev` or `hml` without being asked |
| List services and volumes directly in `resources` | `group()`, unless the user explicitly asks for a canvas group |
| Put every service, volume and bucket in `us-east4-eqdc4a` (US East, Virginia), the region closest to Brazil (`IN_REGION`, `REGION`, `BUCKET_REGION`, section 5b) | Leaving the region unset (Railway's default), or any other region unless the user asks for it |

Why: one reviewed file is the source of truth (plan before apply, no drift); all infrastructure lives under one `infra/` folder, one subfolder per tool, so adding OpenTofu doesn't scatter it; each resource has exactly one owner tool, so the tools never fight over it; the project is named like the repo, so it is easy to find in the dashboard and CLI; deploys happen only when we say so; the Dockerfile pins the image's `major.minor`, it runs the same locally, and Dependabot proposes each new minor; generic names survive switching Postgres versions or engines and keep variable references (`${{database.…}}`) stable across projects; confirmed limits keep the cost and the risk of a service that is too small in the user's hands, and volumes can be grown later but not shrunk; the same short environment names everywhere make commands and dashboards predictable; our users are in Brazil, and US East has the lowest latency to them, with every service next to its data on the private network.

## 2. Names

Name by what the service does for the app, lowercase kebab-case. A volume is `<service>-data`.

| Role | Service | Volume |
|---|---|---|
| Relational / document database | `database` | `database-data` |
| Cache / queue broker | `cache` | `cache-data` |
| Search | `search` | `search-data` |
| HTTP API | `api` | |
| Frontend | `web` | |
| Background jobs | `worker` | |
| Scheduled job | `cron` | |
| Object storage bucket | `storage` | |

When there are two of a role, add the role-level difference, not the tech: `database-analytics`, `worker-email`.

The project is named exactly like the git repo, character for character: repo `contention` → project `contention`. Take the name from the `origin` remote (`basename -s .git "$(git remote get-url origin)"`), or the repo folder (`basename "$(git rev-parse --show-toplevel)"`) if there's no remote. Never accept the random name Railway generates when no name is given. The repo name appears only in the project (and `<repo>-infra` in `infra/railway/package.json`), never in service names.

### 2a. Environments

| Environment | Name | When |
|---|---|---|
| Production | `prd` | Always. The only one by default |
| Development | `dev` | Only if the project needs one |
| Homologation | `hml` | Only if the project needs one |

Railway creates every new project with an environment called `production`, and `environments: ["prd"]` in `railway.ts` doesn't rename it: the plan goes on against the old name without a warning. Rename it right after `railway init`, before the first plan. The CLI has no command for it, but its API does, and it keeps services, volumes, data and variables:

```bash
railway environment list --json     # the id of "production"
railway api 'mutation($id:String!,$n:String!){ environmentRename(id:$id, input:{name:$n}){ id name } }' --raw-var id=<id> --raw-var n=prd
railway link --project <project-id> --environment prd   # the local link keeps the old name, and says "Environment is deleted"
```

Never create a new `prd` next to `production` and delete the old one: that loses the volumes. In a project that already runs, ask before renaming, and look for the old name in CI, scripts and `ctx.isEnvironment()` first.

## 3. Layout

All infrastructure lives in `infra/`, one folder per tool. Each tool folder is one apply root with its own state; inside it, one file per service (Railway) or per concern (OpenTofu).

```
infra/
  railway/                   # Railway IaC (this skill)
    package.json             # the IaC SDK + plan/apply/deploy scripts (section 5)
    tsconfig.json
    railway.ts               # entry: wires services together, lists every resource
    shared.ts                # values used by more than one service (domains, origins, shared builders)
    services/
      api.ts                 # one file per service, named after the service
      database.ts            # a service and the volumes it owns live in the same file
  tofu/                      # OpenTofu, only when the project has resources outside Railway (the `tofu` skill)
  images/                    # Dockerfiles of infrastructure services, one folder per service
    database/Dockerfile
    cache/Dockerfile
api/Dockerfile               # app Dockerfiles stay with the app code (or `.` if the repo is a single app)
web/Dockerfile
```

Don't split `infra/` by service with each tool's files inside (`infra/api/{railway.ts,main.tf}`): Railway's entry file must list every resource and OpenTofu would need one state per service, so both tools would fight the layout.

`infra/railway/` is its own small Node package (Node 22+): the SDK is installed there, not at the repo root, so non-Node repos need no root `package.json`. Use the repo's package manager (`pnpm` if there's a `pnpm-lock.yaml`, etc.; default `pnpm`). Commit the lockfile; add `infra/railway/node_modules/` to `.gitignore`.

Pin exact versions (no `^`). Check the current ones with `npm view railway version` and `npm view typescript version`.

The Railway CLI only looks for `.railway/railway.ts` in the current folder, so every `railway config plan` / `apply` passes `--file infra/railway/railway.ts` (the scripts in section 5 do). Don't use pinned plans (`plan --out` / `apply --plan`): `apply --plan` only works with a `.railway/` folder.

## 4. Setup flow

1. `railway whoami`. If not logged in, ask the user to run `! railway login`.
2. Link or create the project from the repo root: `railway link` (existing) or `railway init --name <repo>` (new; always pass `--name`, or Railway generates a random one). Never pick "deploy from GitHub". Rename its `production` environment to `prd` (section 2a). Then check `railway status --json`: if the project name isn't the repo name (section 2), rename it. `project("<repo>")` in `railway.ts` sets the name; if `pnpm plan` doesn't show the rename, ask the user to rename it in the dashboard (project Settings → General), since the CLI has no rename command.
3. If `railway.json` / `railway.toml` exists: `railway config migrate` (dry run), review, then `railway config migrate --apply --delete-files`. If the project already has services: `railway config pull`. Both write to `.railway/`: move the result to `infra/railway/` (section 4a), then split it into the layout above and rename and convert services to these rules.
4. Otherwise write the files in section 5 and the Dockerfiles in section 6. (`railway config init` only creates a single-file starter in `.railway/`; don't use it.)
5. Ask the user for the vCPU and memory of each service (section 5a), and write only what they confirmed.
6. In `infra/railway/`: install, `pnpm typecheck`, `pnpm plan`, show the user the plan, then `pnpm apply`. Destructive changes (deletes, renames, which recreate the resource and lose volume data) need explicit user approval before `--confirm-destructive`.
7. Deploy each service with its `deploy:<service>` script (section 7).

### 4a. Migrating the old layout

Older versions of these rules used `.railway/` at the repo root and `infra/<service>/Dockerfile`. Move them without changing any resource:

1. `git mv .railway infra/railway`, and `git mv infra/<service> infra/images/<service>` for each infrastructure Dockerfile folder.
2. In `infra/railway/package.json`, change every `cd ..` to `cd ../..`, add `--file infra/railway/railway.ts` to `plan` and `apply`, and point each `deploy:<service>` at its new folder (section 5). Update `.gitignore` (`.railway/node_modules/` → `infra/railway/node_modules/`) and any CI that runs the scripts.
3. Remove `source: empty()` from every service (and `empty` from the imports); see section 5.
4. In `infra/railway/`: `pnpm install`, `pnpm typecheck`, `pnpm plan`. The plan must show no changes. If it shows any, stop and show it to the user.

## 5. `infra/railway/` files

Replace `<repo>` with the git repo's name (section 2). Add a `deploy:<service>` script for every service; its path is the folder holding that service's Dockerfile.

`infra/railway/package.json`:

```json
{
  "name": "<repo>-infra",
  "private": true,
  "type": "module",
  "scripts": {
    "typecheck": "tsc --noEmit -p .",
    "plan": "cd ../.. && railway config plan --file infra/railway/railway.ts",
    "apply": "cd ../.. && railway config apply --file infra/railway/railway.ts",
    "deploy:api": "cd ../.. && railway up api --path-as-root --service api --ci --message \"api $(git rev-parse --short HEAD)\"",
    "deploy:database": "cd ../.. && railway up infra/images/database --path-as-root --service database --ci --message \"database $(git rev-parse --short HEAD)\""
  },
  "devDependencies": {
    "railway": "3.21.0",
    "typescript": "7.0.2"
  }
}
```

`infra/railway/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "noEmit": true,
    "allowImportingTsExtensions": true,
    "skipLibCheck": true,
    "types": []
  },
  "include": ["**/*.ts"],
  "exclude": ["node_modules"]
}
```

`infra/railway/shared.ts`:

```ts
/** Values shared by every service definition. */

/**
 * Services have no source on purpose (no `source` key): deploys only happen from the CLI
 * (`pnpm deploy:<service>` in this folder, wrapping `railway up`).
 */
export const dockerfile = { builder: "DOCKERFILE", dockerfilePath: "Dockerfile" } as const;

/** Sizes are whole GB, the unit the Railway dashboard shows. Anything else fails plan/apply. */
const wholeGB = (gb: number) => {
  if (!Number.isInteger(gb) || gb < 1) throw new Error(`Railway sizes must be whole GB, got ${gb}`);
  return gb;
};

/**
 * Per-replica limits: vCPU, and memory in whole GB or exactly 0.5. There is no default on purpose:
 * the user confirms the values of every service.
 */
export const limits = (cpu: number, memoryGB: number) =>
  ({
    limitOverride: { containers: { cpu, memoryBytes: (memoryGB === 0.5 ? 0.5 : wholeGB(memoryGB)) * 1_000_000_000 } },
  }) as const;

/**
 * Region for every service and volume: US East (Virginia), the closest to Brazil.
 * Spread `IN_REGION` into every service(); volumes get it through SMALLEST_VOLUME.
 */
export const REGION = "us-east4-eqdc4a";
export const IN_REGION = { regions: { [REGION]: 1 } } as const;
/** Buckets use their own region codes: "iad" is the same Virginia location. Immutable after creation. */
export const BUCKET_REGION = "iad" as const;

/** Volume of `gb` whole GB, in REGION. Volumes can grow later (online), never shrink. */
export const volumeSize = (gb: number) =>
  ({ sizeMB: wholeGB(gb) * 1000, allowOnlineResize: true, region: REGION }) as const;
export const SMALLEST_VOLUME = volumeSize(1);

/** Public hostnames. */
export const WEB_ORIGIN = "https://example.com";
export const API_DOMAIN = "api.example.com";
```

`infra/railway/services/database.ts`:

```ts
import { service, volume } from "railway/iac";
import { IN_REGION, SMALLEST_VOLUME, dockerfile, limits } from "../shared.ts";

/** Postgres built from infra/images/database/Dockerfile, data on the database-data volume. */
export function database() {
  const data = volume("database-data", SMALLEST_VOLUME);
  const db = service("database", {
    build: dockerfile,
    deploy: limits(<vCPU>, <GB>), // the values the user confirmed
    ...IN_REGION,
    volumeMounts: { "/var/lib/postgresql/data": data },
    env: {
      POSTGRES_USER: "app",
      POSTGRES_DB: "app",
      POSTGRES_PASSWORD: "${{secret(32)}}",
      PGDATA: "/var/lib/postgresql/data/pgdata", // subfolder: the volume root has lost+found
    },
  });
  return { db, data };
}
```

`infra/railway/services/api.ts`:

```ts
import { service, type ResourceNode } from "railway/iac";
import { API_DOMAIN, IN_REGION, WEB_ORIGIN, dockerfile, limits } from "../shared.ts";

/** HTTP API built from api/Dockerfile. Takes the services it depends on. */
export function api(db: ResourceNode) {
  /** Railway reference to one of db's variables: ${{database.VAR}} */
  const dbVar = (name: string) => "${{" + db.name + "." + name + "}}";

  return service("api", {
    build: dockerfile,
    deploy: limits(<vCPU>, <GB>), // the values the user confirmed
    ...IN_REGION,
    healthcheck: "/health",
    domains: [API_DOMAIN],
    env: {
      CORS_ORIGIN: WEB_ORIGIN,
      DATABASE_URL: `postgresql://${dbVar("POSTGRES_USER")}:${dbVar("POSTGRES_PASSWORD")}@${dbVar("RAILWAY_PRIVATE_DOMAIN")}:5432/${dbVar("POSTGRES_DB")}`,
    },
  });
}
```

`infra/railway/railway.ts`:

```ts
import { defineRailway, project } from "railway/iac";
import { api } from "./services/api.ts";
import { database } from "./services/database.ts";

/**
 * <repo>'s Railway infrastructure. Each service lives in its own file under ./services.
 *
 *   railway link                      # once, from the repo root: pick the project/environment
 *   pnpm plan                         # preview
 *   pnpm apply                        # apply settings (never deploys code)
 *   pnpm deploy:api                   # deploy code from this machine (railway up)
 *
 * Services are never connected to GitHub: every deploy is an explicit CLI upload.
 *
 * Every resource Railway should keep must be listed below: anything omitted is deleted on apply.
 */
export default defineRailway(() => {
  const { db, data } = database();
  const backend = api(db);

  return project("<repo>", { // exactly the git repo's name
    environments: ["prd"],
    resources: [backend, db, data],
  });
});
```

- One file per service in `services/`, named exactly like the service (`services/worker-email.ts` → `service("worker-email")`). Each exports a function that takes the nodes it depends on and returns its service, plus any volume it owns. `railway.ts` only wires and lists them; no service config there.
- Pass `ctx` (the `defineRailway` callback's argument) into a service function only when it varies by environment (`ctx.isEnvironment("prd")`).
- `shared.ts` holds only what two or more services use. Something used by one service stays in its file.
- No `source` key on any service: no repo, no image. Code arrives only through `railway up`. Don't write `source: empty()`: Railway stores no source as `null`, so the plan shows `source.type (null → "empty")` after every apply and never reaches zero changes (`source: null` doesn't typecheck).
- Secrets: generate with `"${{secret(32)}}"` or set out of band with `railway variable set` and keep them in the file as `preserve()`. Never commit real secret values. Don't use `ctx.randomString()` for secrets: it is a deterministic hash.
- Wire services with Railway references (`${{database.VAR}}`, or `db.env.VAR` for a whole value) over the private network (`RAILWAY_PRIVATE_DOMAIN`). No public TCP proxy on a database unless the user asks.
- Values OpenTofu creates (an API key for an outside service, say) are set with `railway variable set` and kept here as `preserve()`. Values OpenTofu needs from Railway (a custom domain's CNAME target) go into its tfvars. Apply Railway first, then OpenTofu.
- Every service and volume must be in `resources`: omitting one deletes it on the next apply. List them directly. Use `group()` only when the user explicitly asks for a canvas group: it is only visual.
- Import between these files with the `.ts` extension: the CLI loads them with Node, which doesn't find them without it.

### 5a. Sizing

**vCPU and memory are the user's decision, for every service, every time.** Before writing `limits(...)` for a new service, or changing the one of an existing service:

1. Suggest a vCPU and a memory value per service, each with its reason: what the image documents, or a peak you measured (`/sys/fs/cgroup/memory.peak` and `memory.stat` inside the container).
2. Ask the user to confirm or change them, service by service, and wait. An approval of the plan as a whole is not a confirmation if the values and the reasons were not in front of them.
3. Write exactly what they answered, and a comment when there is a reason worth keeping.

If a service is OOM-killed or throttled, report it with the numbers and suggest a new value: don't raise it yourself. Suggest small steps, not the plan maximum. `limits(0.5, 0.5)` is the smallest Railway is known to accept, and it documents no floor. Unset limits default to the plan maximum, so always set them.

Memory is in whole GB, or exactly half a GB. Other fractions and MB amounts throw in `pnpm plan`.

Every `volume()` gets `SMALLEST_VOLUME`, whole GB only. Go above it, as `volume("<name>", volumeSize(2))`, when the data or its known growth doesn't fit, with that reason in a comment. Never shrink an existing volume: Railway can only grow them.

Migrating older versions of these rules:
- `limits(cpu, <MB>)`: convert to GB rounded **up** (`500` → `0.5`, `1500` → `2`), and every volume's `sizeMB` to `volumeSize(<GB>)` rounded up. Rounding up only grows resources, so no volume shrinks.
- `SMALLEST_LIMITS`: replace each use with `limits(...)` and the same values, then ask the user to confirm them.

Show the user the `pnpm plan` output and get approval before `pnpm apply`.

### 5b. Region

Every `service()` spreads `...IN_REGION` (one replica in `us-east4-eqdc4a`), every `volume()` gets `region: REGION` (already in `SMALLEST_VOLUME`) and every `bucket()` gets `region: BUCKET_REGION`. A volume must be in the same region as the service it's mounted on. For more replicas, keep the region and raise the count: `regions: { [REGION]: 2 }`, with a comment saying why.

Use another region only when the user asks for it (for example users outside Brazil), and change `REGION` in `shared.ts`, not per service.

Moving an existing project: a service's region change redeploys it in the new region. A volume's region change migrates its data, which means downtime for the service using it, and a bucket's region can't change at all. Show the user the `pnpm plan` output and get explicit approval before applying a volume or bucket region change.

## 6. Dockerfiles

Pin `major.minor` of an official image (`postgres:19.0`, `redis:8.12`), never only the major and never `latest`: the build is the same until someone decides to change it. Dependabot (section 6a) proposes each new minor as a pull request, so security and bug fixes still arrive. Infrastructure Dockerfiles live in `infra/images/<service>/` and stay minimal; config lives in env vars.

A new service always starts on the latest stable release on Docker Hub, never a version from memory or from the examples below. Check it when writing the Dockerfile; this skips `beta` / `rc` and variant tags:

```bash
IMAGE=postgres   # or redis, ...
curl -s "https://hub.docker.com/v2/repositories/library/$IMAGE/tags?page_size=100" \
  | python3 -c "import json,re,sys; print('.'.join(map(str, max(tuple(map(int, t['name'].split('.'))) for t in json.load(sys.stdin)['results'] if re.fullmatch(r'\d+\.\d+', t['name'])))))"
```

An existing database keeps its major: a new major can't read the old data folder, so moving up needs a dump and restore or `pg_upgrade`, planned with the user and never as a side effect of another change. A minor update only restarts the database on the same data.

Postgres uses the Debian variant (the default tag, `postgres:<major>.<minor>`), never `-alpine`: Alpine's musl libc has no system locales such as `pt_BR.UTF-8`, so text sorting and comparison (accents, `ç`) behave differently, and extensions and tooling are less tested on it. The image size saved doesn't matter on Railway.

Examples (the versions were the latest when this was written: check again for a new service):

```dockerfile
# infra/images/database/Dockerfile
FROM postgres:19.0
```

```dockerfile
# infra/images/cache/Dockerfile
FROM redis:8.12-alpine
CMD ["sh", "-c", "exec redis-server --requirepass \"$REDIS_PASSWORD\" --appendonly yes --dir /data"]
```

App Dockerfiles stay in the app's folder: multi-stage build, run as a non-root user, listen on `$PORT`, bind to `::` (Railway's private network is IPv6), add a `.dockerignore`.

### 6a. Dependabot

Every project with Dockerfiles has `.github/dependabot.yml` with a `docker` entry listing every folder that holds a Dockerfile (`infra/images/*` and the app folders). It opens one weekly pull request with the new minors and patches of all base images, and never for a major:

```yaml
# .github/dependabot.yml
version: 2
updates:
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
      # A new major needs a planned migration (section 6), never an automatic PR.
      - dependency-name: "*"
        update-types: ["version-update:semver-major"]
```

- Add the folder whenever you add a Dockerfile, and remove it with the Dockerfile.
- An image can be left out when the user chooses to update it by hand (for example a Postgres tag also pinned in compose files, CI and tests). Add a comment in `dependabot.yml` with the reason and every place to change.
- The rest of the file (other ecosystems, security updates) follows the ck-github plugin's `dependabot` skill, if it's enabled. With that plugin, creating or changing this file needs the user's approval on the permission prompt.
- Merging a Dependabot PR doesn't deploy anything (no GitHub link, section 1). Tell the user to run `pnpm deploy:<service>` afterwards; for `database` that restarts Postgres on the new minor.

## 7. Deploy

From `infra/railway/`: `pnpm deploy:<service>`. Each script runs `railway up <folder> --path-as-root --service <name> --ci` from the repo root with the git short SHA as the message, so it streams the build and fails if the build fails. Add the script whenever you add a service.

After a deploy, check it is healthy: `railway deployment list --service <name> --json` and `railway logs --service <name> --lines 100`. Don't report success until a check passes. For another environment, add `--environment hml` (or a `deploy:<service>:hml` script).

For CI, use a `RAILWAY_TOKEN` project token and run the same scripts (`pnpm apply --yes`, `pnpm deploy:<service>`). Still no GitHub link.

## 8. Check before finishing

```bash
find . \( -name "railway.json" -o -name "railway.toml" -o -name ".railway" \) -not -path "*/node_modules/*"   # should be empty
grep -rnE "github\(|repo:|template\(|postgres\(|mysql\(|redis\(|mongo\(|[^a-z]database\(\"|NIXPACKS|RAILPACK|empty\(|source:" infra/railway --include=*.ts --exclude-dir=node_modules   # should be empty
grep -rn 'service("\|volume("' infra/railway/services                              # names follow section 2, file name = service name
grep -rL "limits(" infra/railway/services                                           # should be empty: every service has limits, confirmed by the user
grep -rnE "SMALLEST_LIMITS|group\(" infra/railway --include=*.ts --exclude-dir=node_modules   # should be empty, unless the user asked for a group
grep -rn 'volume("[^"]*")' infra/railway/services                                  # should be empty: every volume has a size
grep -rnE "memoryBytes|sizeMB|memoryMB" infra/railway --include=*.ts --exclude-dir=node_modules | grep -v "^infra/railway/shared.ts:.*wholeGB("  # should be empty: sizes only via limits(cpu, GB) / volumeSize(GB)
grep -rL "IN_REGION\|regions:" infra/railway/services                               # should be empty: every service has a region
grep -n 'REGION = ' infra/railway/shared.ts                                         # us-east4-eqdc4a, unless the user chose another
grep -n 'environments:' infra/railway/railway.ts                                        # only "prd", plus "dev" / "hml" if needed
railway environment list --json | grep '"name"'                                       # the same names
grep -n 'project("' infra/railway/railway.ts                                        # the repo's name
grep -c -- "--file infra/railway/railway.ts" infra/railway/package.json             # 2: plan and apply
railway status --json | grep -m1 '"name"'                                           # linked project is named like the repo
grep -rhE '^FROM ' infra/images */Dockerfile Dockerfile 2>/dev/null | grep -vE ':[0-9]+\.[0-9]+'   # should be empty: every image pins major.minor (multi-stage app builds included)
grep -n 'package-ecosystem: docker' .github/dependabot.yml   # present, and lists every folder with a Dockerfile (or a comment says why not)
(cd infra/railway && pnpm typecheck)
(cd infra/railway && pnpm plan --detailed-exit-code)                               # exit 0: no drift
```

Fix anything these find in the project you are working on.
