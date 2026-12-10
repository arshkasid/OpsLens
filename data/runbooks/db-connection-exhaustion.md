# Database connection exhaustion

## Symptoms
Applications log "too many connections", "remaining connection slots are reserved", or SQL error 10928 and 10929
("resource limit reached"). Requests time out while CPU on the database looks normal.

## Diagnosis
1. Count sessions by client on Azure SQL:
   ```sql
   SELECT program_name, host_name, COUNT(*) AS sessions
   FROM sys.dm_exec_sessions WHERE is_user_process = 1
   GROUP BY program_name, host_name ORDER BY sessions DESC;
   ```
   On PostgreSQL use `SELECT state, count(*) FROM pg_stat_activity GROUP BY state;`.
2. Look for many `idle in transaction` sessions, which signals code that forgets to commit or dispose.
3. Compare the pool size per instance multiplied by instance count against the server limit. A scale-out event
   multiplies the number of pools and can exceed the cap.
4. Review recent deployments for a changed `Max Pool Size` or a new background job.

## Mitigation
Short term: restart the noisiest app instances to drop their pooled connections, or kill idle sessions:
```sql
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND state_change < now() - interval '5 minutes';
```
Then reduce `Max Pool Size`, add a connection pooler such as PgBouncer, or scale the database tier for a higher worker limit.

## Prevention
Alert when active sessions exceed 80 percent of the limit, always dispose connections in `using` blocks, and set an idle timeout.
