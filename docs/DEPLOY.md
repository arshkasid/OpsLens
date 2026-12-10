# Deploying OpsLens

Free-tier terms, quotas and regional availability change. Check each provider's current pricing
page before relying on anything below, and set a budget alert (see the warning at the end).

## 1. Local, stdio

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[ml]"
opslens --corpus data
```

Client configuration: [CLIENTS.md](CLIENTS.md).

## 2. Docker

```bash
docker build -t opslens:local .
docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD/data:/data:ro" opslens:local
# or: docker compose up --build
```

The image runs as a non-root user, serves streamable-http on `0.0.0.0:8000` (endpoint `/mcp`) and
bakes the fastembed models into `/opt/models` at build time. The `/data` mount is the corpus. The
image contains the sample corpus as a fallback. Tagged releases (`v*`) are pushed to
`ghcr.io/<owner>/opslens` by `.github/workflows/docker.yml`. The package is private by default;
make it public in the GitHub package settings if the VM below should pull it without credentials.

There is no authentication or TLS in the container. See the reverse proxy section in
[CLIENTS.md](CLIENTS.md).

## 3. Oracle Cloud Always Free (Terraform)

`deploy/terraform` creates a VCN, subnet, security list and one `VM.Standard.A1.Flex` ARM instance
(Ubuntu 22.04) that installs Docker via cloud-init and runs the image under systemd.

**You must supply your own OCI credentials.** Nothing is included. Create an Oracle Cloud account,
then either run `oci setup config` (writes `~/.oci/config`, used by the provider's default profile)
or export `TF_VAR_*`/`OCI_*` variables as described in the
[provider docs](https://registry.terraform.io/providers/oracle/oci/latest/docs). Pick your home region:
Always Free resources only work there.

```bash
cd deploy/terraform
cp terraform.tfvars.example terraform.tfvars   # edit values; set allowed_cidr to your IP
terraform init
terraform plan
terraform apply
terraform output mcp_url
```

Notes:

- Defaults (1 OCPU, 6 GB, 50 GB boot volume) sit inside the Always Free allowance at the time of
  writing (up to 4 OCPU and 24 GB of Ampere A1 total, 200 GB block storage). Verify current limits.
- A1 capacity is often exhausted in popular regions; `apply` may fail with "Out of host capacity".
  Retry later or try another availability domain.
- Idle Always Free instances may be reclaimed by Oracle. Read the current policy.
- The security list opens SSH and the MCP port to `allowed_cidr`. The default `0.0.0.0/0` exposes an
  unauthenticated server to the internet; restrict it, or close port 8000, bind to localhost and use a
  Caddy proxy as described in CLIENTS.md.
- The image must be pullable without login (public GHCR package), or adapt `cloud-init.yaml.tftpl`.
- `terraform destroy` removes everything. State is local by default; do not commit `*.tfstate`.

Validation status: `terraform fmt -check` and `terraform validate` pass (Terraform 1.9.8, provider
oracle/oci 6.x). It has not been applied against a real tenancy.

## 4. Azure free tier (notes only, no module provided)

Azure's free account has offered 12 months of a small B-series VM (for example B1s) plus
always-free services such as limited App Service and Container Apps consumption. Terms, VM sizes and
regions change often. Rough options:

- A B1s/B2pts v2 VM with Docker, same cloud-init approach as above (`az vm create --custom-data`).
  B1s (1 GB RAM) is tight for the ML models; use the lexical mode if memory is short.
- Azure Container Apps on the consumption plan, which has a monthly free grant. Scale to zero adds
  cold starts, which matter because model loading takes seconds.

Confirm current free-tier eligibility in the Azure portal before creating anything.

## Warning: set a budget alert

Before creating any cloud resource, set a budget and alert at a low threshold (Oracle: Billing >
Budgets; Azure: Cost Management > Budgets). Free-tier limits are easy to exceed by accident (a
larger shape, extra public IPs, outbound transfer, a leftover resource after the trial ends), and a
misconfigured resource is billed to you. Run `terraform destroy` when finished.
