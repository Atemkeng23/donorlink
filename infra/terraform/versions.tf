terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.15"
    }
  }

  # Same state storage as azure-infra-terraform, separate key. Access through Entra ID, no storage key.
  backend "azurerm" {
    resource_group_name  = "rg-tfstate"
    storage_account_name = "sttfstatezxbv9ocp"
    container_name       = "tfstate"
    key                  = "donorlink.terraform.tfstate"
    use_azuread_auth     = true
  }
}

provider "azurerm" {
  features {}
}
