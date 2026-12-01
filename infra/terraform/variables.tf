variable "location" {
  description = "Azure region. Sweden Central: the subscription quota allows 4 vCPUs there."
  type        = string
  default     = "swedencentral"
}

variable "environment" {
  description = "Environment name, used in resource names and tags."
  type        = string
  default     = "prod"
}

variable "node_vm_size" {
  description = "VM size of the node pool. B2s_v2: 2 vCPUs, 8 GiB."
  type        = string
  default     = "Standard_B2s_v2"
}

variable "node_count" {
  description = "Number of nodes. 2 x 2 vCPUs uses the whole 4 vCPU quota."
  type        = number
  default     = 2

  validation {
    condition     = var.node_count >= 1 && var.node_count <= 2
    error_message = "The subscription quota (4 vCPUs) allows at most 2 nodes of 2 vCPUs."
  }
}

variable "github_oidc_repository" {
  description = <<-EOT
    Repository part of the GitHub OIDC subject, in the immutable form owner@owner_id/name@repo_id.
    GitHub now signs tokens with numeric IDs, so a renamed (or re-created) account or repository
    can never match this credential.
  EOT
  type        = string
  default     = "Atemkeng23@82878042/donorlink@1478583508"
}

variable "github_repository" {
  description = "Repository name (owner/name), used in tags."
  type        = string
  default     = "Atemkeng23/donorlink"
}

variable "github_environment" {
  description = "GitHub environment whose jobs may log in to Azure."
  type        = string
  default     = "production"
}

variable "app_namespace" {
  description = "Kubernetes namespace of the application. The deploy identity is admin of this namespace only."
  type        = string
  default     = "donorlink"
}
