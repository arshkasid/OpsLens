resource "azurerm_monitor_action_group" "oncall" {
  name                = "ag-oncall"
  resource_group_name = var.resource_group_name
  short_name          = "oncall"

  webhook_receiver {
    name        = "chat"
    service_uri = var.chat_webhook_url
  }
}

resource "azurerm_monitor_metric_alert" "cpu_high" {
  name                = "alert-plan-cpu-high"
  resource_group_name = var.resource_group_name
  scopes              = [azurerm_service_plan.web.id]
  severity            = 2
  frequency           = "PT1M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "Microsoft.Web/serverfarms"
    metric_name      = "CpuPercentage"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.oncall.id
  }
}

variable "chat_webhook_url" {
  type      = string
  sensitive = true
}
