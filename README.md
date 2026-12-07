# devquiz

## Local development

`scripts/dev.sh` starts Postgres (docker-compose), applies migrations and runs the API (`uvicorn
--reload`, port 8000) and Next.js (`next dev`, port 3000) with hot reload, so there is no need to
rebuild images. If the compose `api`/`web` containers hold those ports they are stopped (not
removed). Ctrl-C stops the API and the web server; Postgres keeps running.

Local setups have no OAuth apps, so log in with a helper that creates an account and prints a
cookie to paste in the browser console (it refuses to run unless `ENV=local` and the database is
on this machine):

```bash
scripts/dev.sh login you@example.com --admin --points 3000
```

Then open http://localhost:3000/admin. `--points` sets permanent points (to test unlocks).
