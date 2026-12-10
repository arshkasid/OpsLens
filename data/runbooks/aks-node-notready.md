# AKS node NotReady

## Symptoms
`kubectl get nodes` shows one or more nodes in `NotReady`. Pods on the node are stuck in `Terminating` or `Unknown`,
and the cluster autoscaler keeps adding replacement nodes.

## Diagnosis
1. Identify the unhealthy node and read its conditions:
   ```bash
   kubectl get nodes -o wide
   kubectl describe node aks-userpool-12345678-vmss000002
   ```
2. Look for `MemoryPressure`, `DiskPressure` or `PIDPressure` conditions, and for kubelet heartbeats that stopped.
3. Check the scale set instance in the node resource group (the one prefixed `MC_`):
   ```bash
   az vmss list-instances -g MC_myrg_mycluster_westeurope -n aks-userpool-12345678-vmss --query "[].{id:instanceId,state:provisioningState}"
   ```
4. Open the kubelet log through a debug pod: `kubectl debug node/<name> -it --image=busybox -- chroot /host journalctl -u kubelet --since "30 min ago"`.
5. Confirm the node can still reach the API server and the container registry (a blocked egress rule is a frequent cause).

## Mitigation
Cordon and drain the node so workloads move away cleanly:
```bash
kubectl cordon aks-userpool-12345678-vmss000002
kubectl drain aks-userpool-12345678-vmss000002 --ignore-daemonsets --delete-emptydir-data --timeout=300s
```
Then reimage the instance with `az vmss reimage` or delete it and let the autoscaler create a fresh one.
If every node in the pool flaps at once, suspect a recent network policy, UDR or NSG change and revert it first.

## Prevention
Keep at least two nodes per pool, set pod disruption budgets, and alert on node readiness below 100 percent for 10 minutes.
