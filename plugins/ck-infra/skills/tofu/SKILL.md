---
name: tofu
description: "Use for ANY OpenTofu or Terraform work: writing or reviewing .tf / .tfvars files, infra/tofu/, providers, backends or remote state, running tofu or terraform (init, plan, apply, import, state), or adding infrastructure that lives outside Railway (DNS, Cloudflare, AWS, GCP, SaaS providers)."
---

# OpenTofu: only what's outside Railway, one root, state in Cloudflare R2

Apply these rules to every OpenTofu / Terraform task, even if the user did not mention them. If the project already breaks a rule, fix it in what you touch and list the rest in one line at the end. Railway itself is covered by the `railway` skill.

## 1. The rules

| Do | Never |
|---|---|
| Use OpenTofu (`tofu`) for infrastructure **outside** Railway: DNS, Cloudflare, other clouds, SaaS accounts | Managing Railway resources from OpenTofu (the community Railway provider): Railway is owned by `infra/railway/` |
| Give every resource exactly one owner tool | The same resource in OpenTofu and in Railway IaC, or created by hand in a dashboard |
| Keep it in one root module in `infra/tofu/`, one `.tf` file per concern (section 3) | One root (and state) per service, `main.tf` holding everything, or `.tf` files outside `infra/tofu/` |
| Store state in the shared Cloudflare R2 bucket `tofu-state`, key `<repo>/terraform.tfstate`, with `use_lockfile = true` (section 4) | Local state, committed `*.tfstate`, a DynamoDB lock table, or a paid backend (Terraform Cloud, S3 + DynamoDB) |
| One workspace per environment, named like the Railway environment (`prd` always; `dev` and `hml` only if the project has them), each with its `<env>.tfvars` | Environment differences through copied folders, or `default` as a real environment |
| Pin `required_version` and every provider to an exact version; commit `.terraform.lock.hcl` | `~>` / `>=` constraints, or an ignored lock file |
| Pass secrets and provider tokens through environment variables (`TF_VAR_*`, `CLOUDFLARE_API_TOKEN`, `AWS_*`); mark secret variables `sensitive = true` | Secrets in `.tfvars`, in `.tf` defaults, or in outputs that aren't `sensitive` |
| Name resources by role, like Railway services: `cloudflare_dns_record.api`, `aws_s3_bucket.storage` | Names with the product, project or a random suffix: `myapp_api_dns`, `bucket1` |

Why: two tools managing one resource drift and undo each other; a single root keeps one state, one plan and plain references between resources, with no `terraform_remote_state` plumbing; R2 holds a state file for free (10 GB-month, 1M writes and 10M reads a month, no egress fees) and supports the conditional writes `use_lockfile` needs, so no lock table; workspaces named like Railway's environments keep the two in step; exact pins and the lock file make every plan reproducible; the state and tfvars end up in places more people can read than the secrets should.

## 2. When to add it

Only when the project has infrastructure outside Railway. A project that is all Railway has no `infra/tofu/`. Typical reasons: the domain's DNS records (Cloudflare), email (SPF / DKIM / DMARC records), a CDN or WAF rule, a bucket or queue in another cloud, monitoring or error-tracking projects.

## 3. Layout

```
infra/
  railway/                   # Railway IaC (the `railway` skill)
  tofu/
    versions.tf              # required_version + required_providers, exact pins
    backend.tf               # R2 state (section 4)
    providers.tf             # provider blocks, no credentials in them
    variables.tf             # every input; secrets marked sensitive
    outputs.tf
    dns.tf                   # one file per concern, named after it
    email.tf
    prd.tfvars               # non-secret values for each environment
    hml.tfvars               # only if the project has it
    .terraform.lock.hcl      # committed
```

- One file per concern (`dns.tf`, `email.tf`, `storage.tf`, `monitoring.tf`), not per resource type. A resource used by one concern stays in its file.
- `locals` used by several files go in `locals.tf`; don't create it until two files need the same value.
- Add a `modules/` folder only when the same group of resources is repeated (for example several identical sites); not for a single use.
- Add to `.gitignore`: `infra/tofu/.terraform/`, `*.tfstate`, `*.tfstate.*`, `crash.log`. Don't ignore `.terraform.lock.hcl` or the `.tfvars` files (they hold no secrets).

## 4. State in Cloudflare R2

All projects share one private R2 bucket, `tofu-state`, with a location hint of `enam` (Eastern North America, next to Railway's `us-east4-eqdc4a`); each project uses its own key. The bucket is the only resource created by hand, once per Cloudflare account, because OpenTofu needs it before it has any state: `wrangler r2 bucket create tofu-state --location enam`. Create an R2 API token with Object Read & Write on that bucket only; its access key pair is what `tofu` uses.

`infra/tofu/backend.tf` (replace `<repo>` with the git repo's name and `<account_id>` with the Cloudflare account ID, which is not a secret):

```hcl
terraform {
  backend "s3" {
    bucket       = "tofu-state"
    key          = "<repo>/terraform.tfstate"
    region       = "auto"
    endpoints    = { s3 = "https://<account_id>.r2.cloudflarestorage.com" }
    use_lockfile = true # lock with a conditional write next to the state; no DynamoDB

    use_path_style              = true
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_s3_checksum            = true
  }
}
```

Credentials come from the environment: `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` set to the R2 token's key pair. Workspaces store their state under `env:/<workspace>/<repo>/terraform.tfstate` in the same bucket.

The first time a project uses the bucket, check that locking works: run `tofu plan` in two shells at once; the second must fail with `Error acquiring the state lock`. If it doesn't, stop and tell the user before anyone applies.

## 5. Files

`infra/tofu/versions.tf` (check the current versions with `tofu version` and the provider's registry page; pin exactly):

```hcl
terraform {
  required_version = "= 1.13.10"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "= 5.30.0"
    }
  }
}
```

`infra/tofu/providers.tf`:

```hcl
# Token from CLOUDFLARE_API_TOKEN in the environment.
provider "cloudflare" {}
```

`infra/tofu/variables.tf`:

```hcl
variable "zone_id" {
  type        = string
  description = "Cloudflare zone of the project's domain."
}

variable "api_target" {
  type        = string
  description = "CNAME target Railway gives the api service's custom domain (railway domain --service api)."
}
```

`infra/tofu/dns.tf`:

```hcl
resource "cloudflare_dns_record" "api" {
  zone_id = var.zone_id
  name    = "api"
  type    = "CNAME"
  content = var.api_target
  proxied = false # Railway issues the certificate; proxy only if the user asks
  ttl     = 1
}
```

`infra/tofu/prd.tfvars`:

```hcl
zone_id    = "0123456789abcdef0123456789abcdef"
api_target = "abc123.up.railway.app"
```

## 6. Working with Railway

- Railway owns everything inside Railway, including its custom domains (`domains:` in `infra/railway/`). OpenTofu owns the DNS records that point at them.
- Values flow one way per value: what OpenTofu needs from Railway (a custom domain's CNAME target) goes into `<env>.tfvars`; what Railway needs from OpenTofu (an API key it created) is set with `railway variable set` and kept as `preserve()` in `infra/railway/`. Never copy secrets into tfvars.
- Order: `pnpm apply` in `infra/railway/` first, then `tofu apply`, because DNS records need Railway's targets.

## 7. Commands

Run from the repo root with `-chdir`, so the commands are the same everywhere:

```bash
tofu -chdir=infra/tofu init
tofu -chdir=infra/tofu workspace select -or-create prd
tofu -chdir=infra/tofu plan -var-file=prd.tfvars -out=prd.tfplan
tofu -chdir=infra/tofu apply prd.tfplan
```

- Always plan to a file, show the user the plan, then apply that file. Anything that destroys or replaces a resource (`-/+`, `destroy`) needs the user's explicit approval first. Delete the `.tfplan` file after applying, and gitignore `*.tfplan`: it can hold secret values.
- Resources that already exist (made by hand, or by another tool) are brought in with an `import` block in the concern's file, then planned until it shows no changes. Don't recreate them.
- After provider changes, run `tofu -chdir=infra/tofu init -upgrade` and commit the updated `.terraform.lock.hcl`.
- For CI, set the same environment variables as secrets and run the same commands. No Terraform Cloud.

## 8. Check before finishing

```bash
find . -name "*.tf" -not -path "./infra/tofu/*" -not -path "*/.terraform/*"        # should be empty: every .tf file is in infra/tofu/
grep -rnE 'provider "railway"|railwayapp/railway|terraform-community-providers/railway' infra/tofu --include=*.tf   # should be empty
grep -rnE 'version\s*=\s*"[~>]' infra/tofu --include=*.tf                           # should be empty: exact pins only
grep -n 'required_version' infra/tofu/versions.tf                                   # an exact "= x.y.z"
grep -n 'use_lockfile\|tofu-state\|key ' infra/tofu/backend.tf                      # R2, the repo's key, lockfile on
git ls-files infra/tofu | grep -E '\.tfstate|\.tfplan|\.terraform/'                 # should be empty
git ls-files infra/tofu | grep -c '.terraform.lock.hcl'                             # 1: lock file committed
grep -rniE '(token|secret|password|key)\s*=' infra/tofu --include=*.tfvars          # should be empty: no secrets in tfvars
tofu -chdir=infra/tofu fmt -check -recursive
tofu -chdir=infra/tofu validate
tofu -chdir=infra/tofu plan -var-file=prd.tfvars -detailed-exitcode          # exit 0: no drift
```

Fix anything these find in the project you are working on.
