# Load tests

[English](README.md) | [Español](README.es.md)

Load tests exercise API ingestion and read paths before deploying an Azure
environment. The k6 scenario is designed to remain lightweight and reproducible.

## Run

With the local API running:

```bash
k6 run -e BASE_URL=http://localhost:8000 load-tests/telemetry.js
```

The scenario creates an ephemeral buoy at startup and sends seven readings per
iteration through the batch endpoint: two channels for each environmental
sensor and one battery reading. It then queries sensor health, the fleet, and
maintenance issues. It generates test data and must not run against production
without an approved window. Each iteration also persists an A/B health
evaluation and queries its history to measure the operational cost of fallback
decisions.
