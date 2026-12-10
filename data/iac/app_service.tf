resource "azurerm_service_plan" "web" {
  name                = "asp-shop-prod"
  resource_group_name = var.resource_group_name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "P1v3"
}

resource "azurerm_linux_web_app" "shop" {
  name                = "app-shop-prod"
  resource_group_name = var.resource_group_name
  location            = var.location
  service_plan_id     = azurerm_service_plan.web.id
  https_only          = false

  site_config {
    always_on         = true
    health_check_path = "/healthz"
  }

  app_settings = {
    "SQL_PASSWORD" = "@Microsoft.KeyVault(SecretUri=https://kv-prod-core.vault.azure.net/secrets/sql-pass/)"
  }
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  default = "westeurope"
}
