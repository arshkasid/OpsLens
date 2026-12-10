# Failed Azure DevOps deployment

## Symptoms
A YAML release pipeline fails at the deploy stage while the build stage succeeds.

## Diagnosis
1. Read the failing task log and note the first error, not the last.
2. Confirm the service connection is valid and its secret has not expired.
3. Compare the variable group values between the failing and last-good environments.

## Rollback
Redeploy the last successful artifact to the same environment and open an incident ticket.
