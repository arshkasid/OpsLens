# Disk full on a Linux VM

## Symptoms
Writes fail with "No space left on device", services crash on start, logs stop, and `df -h` shows a filesystem at 100%.
Sometimes `df` says plenty of space is free but inodes are exhausted.

## Diagnosis
1. Find the full filesystem and the largest directories:
   ```bash
   df -hT
   sudo du -xh --max-depth=2 /var | sort -rh | head -20
   ```
2. Check inode usage: `df -i`. Millions of tiny session or cache files cause this.
3. Look for deleted files still held open by a process:
   ```bash
   sudo lsof +L1 | head
   ```
4. Typical offenders: `/var/log` without rotation, Docker layers in `/var/lib/docker`, and core dumps in `/var/crash`.

## Mitigation
- Rotate and compress logs: `sudo logrotate -f /etc/logrotate.conf`, then `sudo journalctl --vacuum-size=500M`.
- Reclaim container space: `docker system prune -af --volumes` (confirm nothing important lives in unnamed volumes).
- Restart the process holding a deleted file so the space is freed.
- To grow an Azure managed disk without downtime on a supported SKU:
  ```bash
  az disk update -g rg-prod -n vm-app01-datadisk --size-gb 256
  sudo growpart /dev/sdc 1 && sudo resize2fs /dev/sdc1
  ```

## Prevention
Alert at 80 percent used, ship logs off the host, and cap Docker log size with `max-size` and `max-file`.
