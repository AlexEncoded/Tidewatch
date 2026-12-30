# Tidewatch

[English](README.md) | [Español](README.es.md)

> A cloud-native platform for monitoring autonomous ocean buoy networks,
> processing telemetry, and detecting maritime anomalies in near real time.

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)](#continuous-integration)
[![Cloud](https://img.shields.io/badge/Cloud-Microsoft%20Azure-0078D4?logo=microsoftazure&logoColor=white)](#architecture)
[![Runtime](https://img.shields.io/badge/Runtime-AKS-326CE5?logo=kubernetes&logoColor=white)](#architecture)
[![IaC](https://img.shields.io/badge/IaC-Terraform-844FBA?logo=terraform)](#architecture)

## Overview

Tidewatch centralizes information from an instrumented buoy fleet measuring
waves, temperature, salinity, pressure, and position. The platform receives
and validates telemetry, identifies anomalous readings, and presents fleet
health to oceanography and maintenance teams.

The product scope is intentionally focused. This repository builds a
reproducible, secure, observable platform that can carry a signal from a buoy
to an operational response.

## Current capabilities

- API for buoy registration and oceanographic, weather, motion, and underwater
  acoustic sensors.
- PostgreSQL persistence with Alembic migrations.
- Buoy telemetry simulator.
- Mean, range, trend, and anomaly analysis.
- Derived alerts and persisted alerts with resolution workflows.
- Buoy location, operating status, and last communication time.
- Validated position updates and location history for movement analysis.
- Experimental distance, displacement, average-speed, and drift analysis.
- Maintenance incidents for abnormal drift.
- CSV exports for one buoy or the whole fleet.
- Pressure-based experimental wave-height estimates and initial sea-state
  classification.
- Salinity telemetry in PSU.
- Redundant A/B sensor channels and sensor-health comparison.
- Redundant A/B batteries and energy-health comparison.
- Reading-quality metadata (`good`, `suspect`, `invalid`) and per-buoy quality
  summaries.
- Invalid readings are retained for audit and excluded from analysis; recent
  invalid or suspect readings create maintenance incidents or warnings.
- Batch telemetry ingestion, with durable asynchronous processing through a
  PostgreSQL-backed worker queue.
- Battery telemetry and low-charge maintenance warnings.
- Redundant environmental and oceanographic sensors: IMU, ambient light, wind,
  currents, turbidity, dissolved oxygen, pH, conductivity, chlorophyll-a,
  rainfall, humidity, and weather measurements.
- Acoustic altimeter, GNSS metadata, and underwater acoustic sensor with
  simulation, diagnostics, metrics, and Grafana dashboards.
- Experimental GNSS/IMU wave-height estimate.
- Operational maintenance incident queue.
- Frontend trajectory view and exports.
- Prometheus metrics and Grafana dashboard.
- Helm chart, Argo CD application, and baseline Kubernetes policies.
- Azure infrastructure defined with Terraform.

## Project direction

Tidewatch grows through small iterations. Each capability should support buoy
operations while improving reproducibility, security, observability,
resilience, or automation.

Azure infrastructure is defined as code. Cost-bearing resources such as Azure
Database for PostgreSQL Flexible Server and AKS are not deployed automatically
in this learning phase.

## Roadmap and TODO

### Near-term platform work

- [x] Validate and render the Helm chart in CI.
- [x] Deploy and smoke-test the chart on local Docker Desktop Kubernetes.
- [x] Prepare Azure Key Vault and Workload Identity in Terraform and Helm.
- [x] Add optional Secrets Store CSI integration to the chart.
- [ ] Validate CSI access in a deployed AKS cluster.
- [x] Gate manual ACR publishing on green CI/security, then update dev GitOps references to immutable images.
- [ ] Deploy the `dev` AKS environment with explicit approval.
- [x] Add the operational buoy map to the frontend.
- [x] Add ingestion load tests.

### Platform evolution

- [x] Add initial redundant A/B sensors and batteries.
- [x] Track reading quality and channel provenance.
- [x] Add salinity and an experimental pressure-based wave estimate.
- [x] Show ocean conditions and sea state in the frontend.
- [x] Add battery monitoring and the internal maintenance queue.
- [x] Simulate dynamic positions and update them from batch telemetry.
- [x] Persist and query buoy position history.
- [x] Add experimental movement and drift analysis.
- [x] Create configurable incidents for excessive buoy drift.
- [x] Export position history and fleet snapshots as CSV.
- [x] Compare A/B batteries and detect degraded units.
- [x] Expose drift and energy health through Prometheus, alerts, and Grafana.
- [x] Add optional OpenTelemetry tracing for the API.
- [ ] Calibrate wave estimates with real reference data.
- [x] Estimate waves experimentally using GNSS and IMU.
- [x] Add GNSS altitude, speed, HDOP, and satellite metadata.
- [x] Support A/B battery batches in telemetry ingestion.
- [x] Process telemetry asynchronously with durable jobs and retries.
- [x] Send external maintenance notifications through a generic webhook.
- [ ] Add `staging` and `production` environments.
- [ ] Implement blue/green or canary deployments.
- [x] Test PostgreSQL backup and restore round trips in CI.
- [ ] Run a remote-storage recovery drill in a deployed environment and measure
  operational RPO/RTO.
- [x] Add a controlled A/B discrepancy chaos scenario.
- [ ] Measure DORA metrics and cost per environment.

### Experimental data and ML work

- [ ] Accumulate enough buoy history.
- [x] Generate deterministic, labelled synthetic temperature datasets for
  data-tooling experiments; generated values are not operational measurements.
- [x] Generate synthetic CSV rows in bounded memory with atomic replacement.
- [x] Run dataset generation, window building, and CPU evaluation through one
  reproducible local command.
- [x] Build chronological, leakage-safe forecast windows from synthetic data.
- [x] Stream ordered synthetic readings into recent windows using bounded
  per-buoy/channel history, resetting at cadence gaps, and atomic output
  replacement.
- [x] Evaluate deterministic CPU reference predictors on train and validation
  windows (MAE/RMSE) before selecting a trained model.
- [x] Stream recent API data through a continuous window pipeline with bounded
  per-buoy/channel history, restart deduplication, and gap/quality resets.
- [ ] Distribute recent-data jobs across workers.
- [x] Fit an experimental one-lag linear CPU model on synthetic train windows
  and compare it with reference predictors on validation data.
- [x] Fingerprint synthetic window artifacts and CPU experiment outputs for
  reproducible local comparisons.
- [x] Evaluate JSONL windows in bounded-memory passes, validate cadence/horizon,
  and detect input changes.
- [x] Report forecast errors separately for normal and injected-anomaly targets.
- [ ] Use Azure GPUs only when the experiment justifies them.
- [x] Version local synthetic datasets, windows, model outputs, and reports with
  schema identifiers, hashes, and experiment manifests; a central registry is
  still pending.

## Architecture

```text
Simulators / Buoys
        │
        ▼
      API ───────────────► Azure Database for PostgreSQL
        │
        ▼
     Worker ─────────────► Alerts and anomalies
        │
        ▼
   Operations frontend

GitHub Actions → Azure Container Registry → Argo CD → Azure Kubernetes Service
                                                        │
                         Azure Monitor · Log Analytics · Managed Grafana
```

### Main services

| Area | Service or technology |
|---|---|
| Application | Frontend, API, and worker containers |
| Cloud | Microsoft Azure |
| Compute | Azure Kubernetes Service (AKS) |
| Images | Azure Container Registry (ACR) |
| Data | Azure Database for PostgreSQL Flexible Server |
| Secrets | Azure Key Vault and Workload Identity |
| Infrastructure | Terraform and Azure Resource Manager |
| Delivery | GitHub Actions, Helm, and Argo CD |
| Observability | Azure Monitor, Log Analytics, Prometheus, and Grafana |
| Security | Microsoft Entra ID, Trivy, Kyverno, and Defender for Cloud |

## Repository structure

```text
apps/             Tidewatch applications
terraform/        Azure infrastructure by environment
kubernetes/       Base manifests and AKS overlays
helm/             Deployment charts
argocd/            GitOps configuration
observability/    Metrics, logs, dashboards, and alerts
security/         Policies and security scanning
load-tests/       Ingestion load tests
chaos/            Resilience experiments
scripts/          Operational automation
runbooks/         Operating procedures
postmortems/      Incident reviews
docs/             Public documentation
```

## Continuous integration

GitHub Actions validates the API, runs tests, compiles Python sources, builds
Docker images, and validates Terraform for `dev`.

Secret, configuration, and image vulnerability scans run with Gitleaks and
Trivy. Helm and Kustomize configurations are rendered in CI to catch deployment
errors before AKS.

The intended release flow includes development smoke tests and controlled
promotion to staging and production. Azure deployment remains approval-gated.

## Local setup

Initial requirements:

- Docker
- Azure CLI
- Terraform
- kubectl
- Helm

```bash
az login
az account set --subscription <SUBSCRIPTION_ID>
docker compose up --build
```

Inject environment-specific configuration and credentials at runtime. Secrets
are not stored in the repository.

## Documentation

- [Architecture](docs/architecture.md)
- [API](docs/api.md)
- [Synthetic temperature datasets](docs/synthetic-temperature-datasets.md)
- [Local operations](docs/operations.md)
- [Azure infrastructure](terraform/README.md)
- [Security](docs/security.md)
- [Disaster recovery](docs/disaster-recovery.md)
- [Silent buoy runbook](runbooks/buoy-silent.md)
- [Load tests](load-tests/README.md)
- [Chaos experiments](chaos/README.md)
- [Postmortems](postmortems/)

Documentation pages are being translated progressively; [the Spanish README](README.es.md)
remains available as the secondary entry point.

## Project status

Current phase: **platform foundations and reproducible experimental data
workflows**. The API, simulator worker, observability, and maintenance queue
cover the planned first-phase sensor suite. Next steps include collecting field
history for sensor calibration and completing deployment-dependent recovery
drills; Azure deployment remains approval-gated.

## License

Not yet defined.
