variable "region" {
  description = "OCI home region. Always Free resources must be created in your home region."
  type        = string
}

variable "compartment_ocid" {
  description = "OCID of the compartment (the tenancy root OCID works)."
  type        = string
}

variable "ssh_public_key" {
  description = "SSH public key (contents) for the 'ubuntu' user."
  type        = string
}

variable "image" {
  description = "Container image to run."
  type        = string
  default     = "ghcr.io/OWNER/opslens:latest"
}

variable "ocpus" {
  description = "OCPUs for the VM.Standard.A1.Flex shape. Always Free allows up to 4 OCPU / 24 GB total per tenancy."
  type        = number
  default     = 1
}

variable "memory_gbs" {
  description = "Memory in GB for the VM."
  type        = number
  default     = 6
}

variable "boot_volume_gbs" {
  description = "Boot volume size in GB (Always Free block storage is limited to 200 GB total)."
  type        = number
  default     = 50
}

variable "allowed_cidr" {
  description = "CIDR allowed to reach SSH (22) and the MCP port (8000). Restrict this; the server has no auth."
  type        = string
  default     = "0.0.0.0/0"
}

variable "mcp_port" {
  description = "Host port published for the MCP streamable-http endpoint."
  type        = number
  default     = 8000
}

variable "corpus_git_url" {
  description = "Optional public git URL cloned to /opt/opslens/data and mounted read-only at /data. Empty uses the sample corpus baked into the image."
  type        = string
  default     = ""
}
