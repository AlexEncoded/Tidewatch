# Runbook: silent buoy

[English](buoy-silent.md) | [Español](buoy-silent.es.md)

## Signal

Prometheus fires `TidewatchBuoySilent` when an active buoy has not reported
for more than 30 minutes. The same condition appears in
`/api/v1/maintenance/issues` as `silent_buoy`.

## Diagnosis

1. Review the issue and confirm which buoy is affected.
2. Check `last_seen_at` and the latest readings from each sensor.
3. Check for an A/B discrepancy or low battery.
4. Review worker and API logs, and verify buoy connectivity.
5. Confirm the buoy is not intentionally in `maintenance` status.

## Action

- If the buoy is reachable, restart its acquisition process and verify a
  reading from both channels.
- If the battery is below 20%, open a maintenance intervention.
- If only one channel has failed, keep the buoy under observation and replace
  the degraded sensor.
- Do not mark the buoy as recovered until valid telemetry is observed.

## Verification

```bash
curl http://localhost:8000/api/v1/maintenance/issues
curl http://localhost:8000/api/v1/buoys/<BUOY_ID>/sensor-health
curl http://localhost:8000/api/v1/buoys/<BUOY_ID>/battery
```

Record the cause, duration, and action taken in a postmortem if the incident
affected data or availability.
