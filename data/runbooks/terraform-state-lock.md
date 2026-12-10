# Terraform state lock stuck

## Symptoms
`terraform plan` or `apply` aborts with "Error acquiring the state lock" and prints a lock ID, the holder, and a
creation time. A cancelled pipeline run or a crashed laptop session usually left it behind.

## Diagnosis
1. Read the lock message. Note `ID`, `Who`, `Created`, and `Operation`.
2. Confirm nobody is genuinely running an apply: check the pipeline history and ask in the infra channel.
3. With the azurerm backend the lock is a lease on the state blob. Inspect it:
   ```bash
   az storage blob show --account-name sttfstateprod --container-name tfstate --name prod.terraform.tfstate \
     --query "properties.lease" -o json
   ```
   A `leased` status with state `locked` is the lock.

## Mitigation
Only after you are sure no run is active, release it with Terraform:
```bash
terraform force-unlock 3f2c9a1e-7b44-4d0e-9a52-5c1d0b7e8f10
```
If force-unlock fails, break the lease on the blob:
```bash
az storage blob lease break --account-name sttfstateprod --container-name tfstate --blob-name prod.terraform.tfstate
```
Then rerun `terraform plan` and compare against the expected change set before applying.

## Rollback
Never delete the state blob. If a half-finished apply corrupted state, restore the previous blob version
(versioning is enabled on the container) and run `terraform refresh`.

## Prevention
Set `-lock-timeout=10m` in pipelines, run one apply per workspace at a time using a pipeline concurrency gate.
