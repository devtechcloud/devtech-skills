# Runs against a stand-in for Azure: no sign-in, no cost.

mock_provider "azurerm" {
  mock_data "azurerm_resource_group" {
    defaults = {
      location = "uksouth"
    }
  }

  mock_resource "azurerm_container_app_environment" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/shop-test-app/providers/Microsoft.App/managedEnvironments/shop-test"
    }
  }
}

variables {
  name                = "shop-test"
  resource_group_name = "shop-test-app"
  max_replicas        = 1
}

run "costs_nothing_while_idle_and_has_a_limit" {
  assert {
    condition     = azurerm_container_app.app.template[0].min_replicas == 0
    error_message = "It must stop when nobody uses it."
  }

  assert {
    condition     = azurerm_container_app.app.template[0].max_replicas == 1
    error_message = "The limit on copies must reach the app."
  }

  assert {
    condition     = azurerm_container_app_environment.app.location == "uksouth"
    error_message = "It must be in its resource group's region."
  }
}

run "refuses_a_limit_that_could_run_up_a_bill" {
  command = plan

  variables {
    max_replicas = 50
  }

  expect_failures = [var.max_replicas]
}
