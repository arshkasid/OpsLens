resource "azurerm_mssql_server" "orders" {
  name                         = "sql-orders-prod"
  resource_group_name          = var.resource_group_name
  location                     = var.location
  version                      = "12.0"
  administrator_login          = "sqladmin"
  administrator_login_password = "Example-Placeholder-1"
  minimum_tls_version          = "1.2"
}

resource "azurerm_mssql_database" "orders" {
  name        = "orders"
  server_id   = azurerm_mssql_server.orders.id
  sku_name    = "S2"
  max_size_gb = 100
}
