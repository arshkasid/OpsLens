# Application Insights alert tuning

## Symptoms
On-call receives alerts for failed requests that clear themselves, availability tests flap during deploys,
and the team starts ignoring pages from the exception-rate rule.

## Diagnosis
1. List the rules and how often each fired in the last 30 days:
   ```kusto
   AlertsManagementResources
   | where type == "microsoft.alertsmanagement/alerts"
   | summarize fired=count() by tostring(properties.essentials.alertRule)
   | order by fired desc
   ```
2. Check whether the rule uses a static threshold on a metric with strong daily seasonality. Traffic at night makes
   a percent-based failure rate jump on a handful of requests.
3. Check the evaluation window. A one-minute window with a single data point is the usual source of flapping.

## Mitigation
- Replace static thresholds with a dynamic threshold (sensitivity Medium) for request duration and failure counts.
- Evaluate over 5 minutes, require 3 violations out of the last 4 periods before firing.
- Filter synthetic traffic and known bot user agents out of the failure query using `where client_Type != "Bot"`.
- Suppress alerts during release windows with an alert processing rule scoped to the resource group.
- Route low-severity alerts (Sev3 and Sev4) to a chat channel and keep only Sev0 to Sev2 on the pager.

## Validation
Replay the last two weeks of alert history against the new rule, expect at least a 60 percent reduction in pages and no missed incident.
