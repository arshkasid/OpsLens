# OOMKilled pods

## Symptoms
Pods restart repeatedly. `kubectl describe pod` shows `Last State: Terminated, Reason: OOMKilled, Exit Code: 137`.
Restart counts climb and the service has intermittent 502 errors.

## Diagnosis
1. Confirm the reason and the configured limit:
   ```bash
   kubectl get pod api-7d9f -o jsonpath='{.status.containerStatuses[0].lastState.terminated.reason}'
   kubectl get pod api-7d9f -o jsonpath='{.spec.containers[0].resources}'
   ```
2. Compare real usage against the limit: `kubectl top pod api-7d9f --containers`.
3. Plot `container_memory_working_set_bytes` for the last day. A sawtooth that rises steadily until the kill indicates a leak,
   while a spike at start-up suggests the limit is too low for cache warm-up.
4. For .NET or JVM workloads confirm the runtime respects cgroup limits (`-XX:MaxRAMPercentage=75`, or `DOTNET_GCHeapHardLimit`).

## Mitigation
Raise the memory limit and request together so the scheduler reserves enough:
```yaml
resources:
  requests: { memory: "512Mi", cpu: "250m" }
  limits:   { memory: "1Gi" }
```
Apply with `kubectl apply -f deployment.yaml` and watch `kubectl rollout status`. If the cause is a leak, capture a heap dump
before the next kill and roll back to the last good image while the fix is prepared.

## Prevention
Alert when working set exceeds 85 percent of the limit, and run load tests that measure peak memory before release.
