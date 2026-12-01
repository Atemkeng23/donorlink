data "azurerm_client_config" "current" {}

locals {
  name = "donorlink-${var.environment}"
  tags = {
    project     = "donorlink"
    environment = var.environment
    managed_by  = "terraform"
    repository  = var.github_repository
  }
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

# AKS with Entra ID authentication only: no local admin account, Kubernetes RBAC through Azure roles.
resource "azurerm_kubernetes_cluster" "this" {
  name                = "aks-${local.name}"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  dns_prefix          = local.name
  sku_tier            = "Free"

  # A node upgrade needs a surge node, and the 4 vCPU quota is fully used by the pool.
  # This cluster lives a few hours (deployed, demonstrated, destroyed), so automatic
  # upgrades are off (automatic_upgrade_channel left unset). A long-lived cluster would
  # use "patch" and a larger quota.
  node_os_upgrade_channel = "None"

  node_provisioning_profile {
    mode = "Manual"
  }

  local_account_disabled            = true
  role_based_access_control_enabled = true
  oidc_issuer_enabled               = true
  workload_identity_enabled         = true

  azure_active_directory_role_based_access_control {
    tenant_id          = data.azurerm_client_config.current.tenant_id
    azure_rbac_enabled = true
  }

  default_node_pool {
    name                        = "system"
    vm_size                     = var.node_vm_size
    node_count                  = var.node_count
    os_disk_size_gb             = 64
    temporary_name_for_rotation = "tmpsystem"

    # Azure's default, declared so that the plan has no drift.
    upgrade_settings {
      max_surge = "10%"
    }
  }

  identity {
    type = "SystemAssigned"
  }

  # Azure CNI overlay with Cilium: NetworkPolicies of the chart are enforced.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    load_balancer_sku   = "standard"
  }

  tags = local.tags
}

# The person who runs Terraform administers the cluster.
resource "azurerm_role_assignment" "operator_cluster_admin" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service RBAC Cluster Admin"
  principal_id         = data.azurerm_client_config.current.object_id
}

# Identity used by the GitHub Actions deploy workflow, through OIDC: no secret stored anywhere.
resource "azurerm_user_assigned_identity" "deployer" {
  name                = "id-${local.name}-deployer"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

resource "azurerm_federated_identity_credential" "github_production" {
  name                      = "github-${var.github_environment}"
  user_assigned_identity_id = azurerm_user_assigned_identity.deployer.id
  audience                  = ["api://AzureADTokenExchange"]
  issuer                    = "https://token.actions.githubusercontent.com"
  # Only jobs of this repository running in the protected "production" environment.
  subject = "repo:${var.github_oidc_repository}:environment:${var.github_environment}"
}

# Least privilege: fetch the kubeconfig, and administer the application namespace only.
resource "azurerm_role_assignment" "deployer_cluster_user" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service Cluster User Role"
  principal_id         = azurerm_user_assigned_identity.deployer.principal_id
}

resource "azurerm_role_assignment" "deployer_namespace_admin" {
  scope                = "${azurerm_kubernetes_cluster.this.id}/namespaces/${var.app_namespace}"
  role_definition_name = "Azure Kubernetes Service RBAC Admin"
  principal_id         = azurerm_user_assigned_identity.deployer.principal_id
}
