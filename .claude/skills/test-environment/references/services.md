# Databases, containers and app servers

## Choosing a disposable database

| Option | Fits | Watch for |
|---|---|---|
| Testcontainers | the stack has a library for it, tests start their own database | needs a container engine locally and in CI |
| Container started by `testenv start` | several suites share one database | reset between suites |
| The project's compose file | it already has a test service | it may mount real volumes or fixed ports: read it first, with approval |
| Service in CI | PR automation | same engine and version as production |
| Engine installed on the computer, new database | no container engine | use a new database and user, never an existing one |
| Approved shared test server | nothing else is possible | own schema per PR, ask who else uses it |

Use the same engine and major version as production. If the version is unknown, ask.

## Container commands

Name everything after the PR, bind to this computer only, use a free high port, and keep no volume:

```
docker run -d --name testing-pr-7-db --label testing-phase=pr-7 -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=test -e POSTGRES_DB=app_test postgres:16
docker rm -f -v testing-pr-7-db
```

- Without `127.0.0.1:`, a published port may be reachable from the network.
- An open port does not mean the database accepts queries yet. Check with the engine's own command, in the plan, for example `docker exec testing-pr-7-db pg_isready`.
- `docker compose`: give a project name (`-p testing-pr-7`) so it cannot touch the developer's own stack. `down -v` with that name removes only its volumes.
- Pin a version tag. `latest` makes results change by themselves.

**Container engine missing or not running:** ask the user to start it. Do not start or install Docker Desktop yourself. On Windows it needs WSL 2 or Hyper-V, and some companies need a license for it.

## Isolation

- Migrations run from an empty database, using the project's own migration tool. That also tests them.
- Reset between suites: recreate, truncate, or roll back a transaction. Rollback hides commit-time problems, so database-testing should not depend on it.
- Suites that run in parallel need their own database or schema.
- Turn off outgoing email, payments, webhooks and analytics in the app under test, or point them at a stub.

## App under test

Start it with its test configuration, using `testenv start app --gate G-007 --background --ready http://127.0.0.1:<port>/<health path> "<command from the plan>"`. Check that no variable from the developer's shell or `.env` points it at a real system: many frameworks load `.env` by themselves. If the app cannot run yet because parts are missing, record ui-e2e as `not_run` instead of building a substitute app.

## CI

Propose changes to the workflow as a diff. Use the CI system's service containers with a health check, the same versions as locally, secrets from the CI secret store, and cached dependencies. Pull requests from forks get no secrets.
