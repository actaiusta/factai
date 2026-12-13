# Deploying the API

Deploys happen from the `main` branch only.

## When

Deploy windows are Monday to Friday, 09:00 to 16:00 CET. Friday deploys are allowed
for fixes that do not change the database schema.

## Steps

1. Check that the pipeline on `main` is green.
2. Run the migrations:

   ```bash
   export DATABASE_URL=postgres://deployer:Tr0ub4dor-and-3@db.internal:5432/api
   ./manage.py migrate
   ```

3. Roll out with `kubectl rollout restart deployment/api`.
4. Watch the error rate on the Grafana dashboard for 15 minutes.

## Rollback

Run `kubectl rollout undo deployment/api`. A rollback never reverts migrations.
