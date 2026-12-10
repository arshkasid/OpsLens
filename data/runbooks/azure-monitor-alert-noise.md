# Azure Monitor alert noise and fatigue

## Symptoms
Hundreds of notifications per week, duplicate pages for one underlying fault (one per VM or per instance),
and an action group that emails a whole distribution list at 3 a.m.

## Diagnosis
1. Export fired alerts and group them by target and rule to find duplicates:
   ```bash
   az monitor activity-log alert list -g rg-monitoring -o table
   az graph query -q "alertsmanagementresources | summarize count() by tostring(properties.essentials.targetResourceName)"
   ```
2. Classify each rule as actionable (a human must do something now), informational, or redundant.
3. Check for rules defined per resource where one rule scoped to a resource group or subscription would do.

## Mitigation
- Use multi-resource metric alert rules and `dimension split` so one rule covers a fleet and groups its notifications.
- Enable alert grouping in the action group and set a smart-group rule to bundle related alerts.
- Add alert processing rules to mute during planned maintenance windows.
- Lower severity for anything nobody acts on, or delete the rule.
- Move email-only action groups to a chat webhook and keep paging for Sev0 and Sev1.

## Success measure
Track the actionable ratio (alerts that led to an action divided by alerts fired). Target above 70 percent.
