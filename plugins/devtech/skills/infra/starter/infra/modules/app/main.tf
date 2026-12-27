# One small web app that costs nothing while nobody uses it.

terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = ">= 5.16.0, < 6.0.0" # each environment pins the exact one
    }
  }
}

variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "image" {
  type    = string
  default = "mcr.microsoft.com/k8se/quickstart@sha256:3a4d93c34c6753f24765ab17a36f1754aee9b02082b7d9553d17697b9e8252c4" # Microsoft's sample page. Give your own by digest too, so that production gets what test had.
}

variable "port" {
  type    = number
  default = 80
}

variable "max_replicas" {
  type        = number
  description = "The most copies that may run, which is what limits the bill."

  validation {
    condition     = var.max_replicas >= 1 && var.max_replicas <= 10
    error_message = "Between 1 and 10. More than that needs a reason and a new cost estimate."
  }
}

data "azurerm_resource_group" "app" {
  name = var.resource_group_name
}

# The network type cannot be changed later. Decide it before real data goes in.
resource "azurerm_container_app_environment" "app" {
  name                = var.name
  resource_group_name = data.azurerm_resource_group.app.name
  location            = data.azurerm_resource_group.app.location
}

resource "azurerm_container_app" "app" {
  name                         = var.name
  resource_group_name          = data.azurerm_resource_group.app.name
  container_app_environment_id = azurerm_container_app_environment.app.id
  revision_mode                = "Single"

  template {
    min_replicas = 0
    max_replicas = var.max_replicas

    container {
      name   = "web"
      image  = var.image
      cpu    = 0.25
      memory = "0.5Gi"
    }
  }

  ingress {
    external_enabled = true
    target_port      = var.port

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}

output "url" {
  value = "https://${azurerm_container_app.app.ingress[0].fqdn}"
}
