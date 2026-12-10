# Message queue backlog (Service Bus)

## Symptoms
Orders or emails are processed late. The `ActiveMessages` metric on a Service Bus queue keeps growing, and the
oldest message age climbs. The dead-letter queue may also fill up.

## Diagnosis
1. Read queue depth and dead-letter count:
   ```bash
   az servicebus queue show -g rg-prod --namespace-name sb-prod-orders -n orders \
     --query "{active:countDetails.activeMessageCount,dead:countDetails.deadLetterMessageCount}"
   ```
2. Check whether consumers are running and scaling. Look at the function app or worker deployment replica count.
3. Inspect dead-lettered messages for `DeadLetterReason`. `MaxDeliveryCountExceeded` means a poison message is being retried.
4. Check for downstream slowness (database or third-party API) that lowers the consumers' throughput.

## Mitigation
- Scale out consumers: `az functionapp plan update` for a higher max burst, or `kubectl scale deployment order-worker --replicas=10`.
- Raise `maxConcurrentCalls` in the host configuration cautiously, watching downstream limits.
- Quarantine poison messages: resubmit from the dead-letter queue only after fixing the handler bug.
- If the backlog contains stale work, drain it with a script that completes messages older than the retention window.

## Prevention
Alert when queue depth exceeds a drain-time budget (depth divided by throughput), configure `MaxDeliveryCount` to 5, and add autoscale on queue length.
