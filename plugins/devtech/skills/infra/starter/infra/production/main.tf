terraform {
  required_version = "1.16.4"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.16.0"
    }
  }

  # The storage account's name comes from the pipeline: STATE_ACCOUNT.
  backend "azurerm" {
    container_name   = "tfstate"
    key              = "app.tfstate"
    use_azuread_auth = true
  }
}

provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy = false
    }
  }

  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none"
  storage_use_azuread             = true
}

variable "subscription_id" {
  type = string
}

variable "project" {
  type = string
}

module "app" {
  source = "../modules/app"

  name                = "${var.project}-production"
  resource_group_name = "${var.project}-production-app"
  max_replicas        = 3
}

output "url" {
  value = module.app.url
}
