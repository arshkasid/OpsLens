# Failed Azure DevOps deployment

## Symptoms
A YAML release pipeline fails at the deploy stage while the build stage succeeds.

## Diagnosis
1. Read the failing task log and note the first error, not the last.
2. Confirm the service connection is valid and its secret has not expired.
3. Compare the variable group values between the failing and last-good environments.

4. Run the failing step with system diagnostics on: queue the pipeline with `System.Debug` set to `true`.
5. If the log says the agent is offline, check the agent pool in Project Settings and restart the self-hosted agent service
   (`sudo ./svc.sh status`).

## Mitigation
Refresh the service connection credential, fix the variable group value, then rerun only the failed stage.

## Rollback
Redeploy the last successful artifact to the same environment and open an incident ticket.
