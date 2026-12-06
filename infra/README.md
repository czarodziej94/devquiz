# Infrastructure (GCP)

Everything below was created once with `gcloud` (no Terraform at this stage). No secrets are stored in the repo.

| Resource | Name | Notes |
|---|---|---|
| Project | `devquiz-app-2026` (number `755647712431`) | billing account in PLN |
| Region | `europe-west1` | for everything |
| Budget | `devquiz-monthly`, 80 PLN | alerts at 50/90/100 %; alerts only, does not stop spending |
| Artifact Registry | `devquiz` (Docker) | cleanup policy: `artifact-registry-cleanup.json` |
| Cloud SQL | `devquiz-db`, PostgreSQL 17, `db-f1-micro`, 10 GB SSD, zonal, **no backups yet** | enable backups in stage 6 |
| Secret Manager | `database-url` | `postgresql+asyncpg://...` URL using the Cloud SQL socket |
| Secret Manager | `admin-password`, `session-secret` | SQLAdmin login password and session signing key (random, created in stage 2); read the password with `gcloud secrets versions access latest --secret=admin-password` |
| Cloud Run services | `devquiz-api`, `devquiz-web` | `min-instances=0`, `max-instances=2` |
| Cloud Run job | `devquiz-migrate` | runs `alembic upgrade head` before each `api` deploy |
| Cloud Run job | `devquiz-import` | imports `content/*.json` (baked into the `api` image) as drafts; never overwrites approved questions |

## Service accounts

- `devquiz-api`: runtime of `api` and the migration/import jobs. `roles/cloudsql.client` (project) and `roles/secretmanager.secretAccessor` on `database-url`, `admin-password` and `session-secret` only.
- `devquiz-web`: runtime of `web`. No roles.
- `github-deployer`: used by GitHub Actions. `roles/run.admin` (project), `roles/artifactregistry.writer` on the `devquiz` repository, `roles/iam.serviceAccountUser` on the two runtime accounts.

## Keyless GitHub -> GCP (Workload Identity Federation)

Pool `github`, provider `github-oidc`. The provider only accepts tokens where
`assertion.repository == 'czarodziej94/devquiz' && assertion.ref == 'refs/heads/main'`,
so pull requests cannot deploy. Only `main` can impersonate `github-deployer`.

## Deployment

`.github/workflows/deploy.yml` runs on every push to `main`: build and push `api`, run migrations (Cloud Run job), import questions (Cloud Run job), deploy `api`,
build `web` with the `api` URL baked in (`API_URL` build arg, see `frontend/next.config.ts`), deploy `web`, smoke test `/api/health`.

Images must be `linux/amd64`, which is why they are built on the GitHub runner and not on an ARM Mac.

## Cost notes

Cloud SQL is the only meaningful cost (about 35-40 PLN per month while the instance runs). To stop paying for the machine between work sessions:

```bash
gcloud sql instances patch devquiz-db --activation-policy=NEVER   # stop (storage still billed)
gcloud sql instances patch devquiz-db --activation-policy=ALWAYS  # start
```

The `api` health endpoint then reports `db: "error"` until the instance is started again.
