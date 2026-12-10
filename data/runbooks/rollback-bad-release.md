# Rolling back a bad release

## Symptoms
After a deployment, error rate or latency jumps, key user journeys fail, or a smoke test in the post-deploy stage goes red.

## Decision
Roll back first, investigate second, when the error budget burn is fast. Agree the decision with the incident commander
and write the time of the decision in the incident channel.

## Mitigation
Pick the quickest safe path:
1. Slot swap back (App Service):
   ```bash
   az webapp deployment slot swap -g rg-prod -n app-shop --slot staging --target-slot production
   ```
   The previous production build now sits in the staging slot, so swapping again restores it.
2. Kubernetes:
   ```bash
   kubectl rollout history deployment/shop-api
   kubectl rollout undo deployment/shop-api --to-revision=14
   kubectl rollout status deployment/shop-api
   ```
3. Pipeline: rerun the last green release from the Azure DevOps Releases page with the previous artifact version.
4. Feature flag: switch the flag off if the change is dark-launched; no redeploy needed.

## Database changes
If the release ran a schema migration, do not roll back the code until you confirm the previous version tolerates the new
schema. Prefer expand and contract migrations so that old and new code both work.

## After rollback
Confirm the error rate returned to baseline for 15 minutes, freeze further deployments, and open a blameless review.
