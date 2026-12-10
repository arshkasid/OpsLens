resource "azurerm_kubernetes_cluster" "main" {
  name                = "aks-shop-prod"
  resource_group_name = var.resource_group_name
  location            = var.location
  dns_prefix          = "shopprod"

  default_node_pool {
    name                 = "system"
    vm_size              = "Standard_D4s_v5"
    enable_auto_scaling  = true
    min_count            = 2
    max_count            = 6
    vnet_subnet_id       = var.aks_subnet_id
  }

  identity {
    type = "SystemAssigned"
  }

  network_profile {
    network_plugin = "azure"
    network_policy = "calico"
  }

  azure_policy_enabled = true
}

variable "aks_subnet_id" {
  type = string
}
