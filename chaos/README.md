# Chaos experiments

[English](README.md) | [Español](README.es.md)

Run chaos experiments only in controlled environments and within an approved
recovery window. No experiment should target production by default.

## Initial experiments

| Experiment | Objective | Success signal |
|---|---|---|
| Stop the simulator | Validate silent-buoy detection | `TidewatchBuoySilent` fires within the threshold |
| Temporarily block the API | Validate health checks and recovery | Kubernetes restarts or recovers the service |
| Delete a worker pod | Validate GitOps reconciliation | Argo CD/Deployment restores the replica |
| Inject an A/B discrepancy | Validate sensor health | `TidewatchSensorDegraded` appears |

The reproducible experiment `inject_ab_discrepancy.py` creates an ephemeral
buoy, sends two diverging A/B temperature readings, and verifies that the API
marks the sensor as `degraded`:

```bash
python chaos/inject_ab_discrepancy.py --api-url http://localhost:8000
```

Run it only against a local or ephemeral environment. Remove the created buoy
according to the environment cleanup procedure after the test.

## Rules

- Document the hypothesis, duration, environment, and rollback before starting.
- Monitor `/health`, `/metrics`, logs, and the maintenance queue.
- Stop the experiment if it affects persisted data.
- Record results in `postmortems/` when a weakness is found.
