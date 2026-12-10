# Terraform drift detection and reconciliation

## Symptoms
A nightly `terraform plan` shows unexpected changes although no code was merged. Someone edited a resource in the
Azure portal, a policy remediation changed a setting, or an autoscaler altered a count.

## Diagnosis
1. Run a refresh-only plan to see real versus recorded state without proposing code changes:
   ```bash
   terraform plan -refresh-only -out=drift.tfplan
   terraform show drift.tfplan
   ```
2. Use the Activity Log to find who changed the resource and when:
   ```bash
   az monitor activity-log list --resource-group rg-prod --offset 7d --query "[?operationName.value=='Microsoft.Web/sites/config/write'].{who:caller,when:eventTimestamp}" -o table
   ```
3. Decide whether the manual change is legitimate (keep it) or an accident (revert it).

## Mitigation
- To revert reality to code: `terraform apply` the normal plan.
- To keep the manual change: update the `.tf` file to match, then accept it into state with `terraform apply -refresh-only`.
- For attributes managed elsewhere (tags added by policy, autoscaled counts) add a `lifecycle { ignore_changes = [tags, capacity] }` block.
- For resources created by hand that should be managed, use `terraform import <address> <azure-resource-id>` or an `import` block.

## Prevention
Schedule a drift-check pipeline that fails and posts to chat when the plan is non-empty, and remove portal write access in production.
