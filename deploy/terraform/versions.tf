terraform {
  required_version = ">= 1.5"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 6.0"
    }
  }
}

# Credentials are NOT included. Supply your own via ~/.oci/config (default profile),
# or the TF_VAR_/OCI_* environment variables described in docs/DEPLOY.md.
provider "oci" {
  region = var.region
}
