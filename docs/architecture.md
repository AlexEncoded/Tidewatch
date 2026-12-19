# Tidewatch architecture

[English](architecture.md) | [Español](architecture.es.md)

Tidewatch is a modular monolith for collecting buoy telemetry, evaluating
sensor health, and supporting maintenance operations. Its layers are separated
so domain rules can be tested independently while the product remains one
operational deployment.

## System overview

```text
Buoys and simulator
        │ telemetry batches
        ▼
HTTP API ───────────────► PostgreSQL
   │                         ▲
   ├── sensor and fleet use cases
   ├── analytics and maintenance
   └── Prometheus / OpenTelemetry
                             │
                       durable jobs
                             │
                             ▼
                          Workers
                             │
                    maintenance webhooks

GitHub Actions → ACR → Argo CD → AKS
                                  │
                   Azure Database for PostgreSQL
```

Azure resources are defined with Terraform and deployed through Helm and Argo
CD. A real `dev` deployment is still approval-gated; local development and CI
provide the currently validated runtime.

## Telemetry flow

A buoy submits readings with measurement time, device and sensor provenance,
A/B channel identity, and quality metadata. The HTTP adapter validates the
request and maps it to an application command. Application services build
validated domain snapshots and use output ports to persist readings and publish
metrics within a unit of work.

```text
Buoy → HTTP schema → application use case → domain snapshots
                                           │
                                           ├── PostgreSQL adapter
                                           ├── metrics adapter
                                           └── maintenance use cases
```

When `TELEMETRY_INGESTION_MODE=queued`, the API stores the validated batch as
a durable PostgreSQL job and returns `202 Accepted`. Workers claim jobs with
leases, retry transient failures with bounded backoff, and persist the readings
and job completion atomically. Synchronous ingestion remains the default.

## Modular monolith and bounded contexts

| Context | Responsibility |
|---|---|
| `fleet` | Buoys, physical devices, identity, status, and locations |
| `telemetry` | Batch ingestion, provenance, and telemetry job lifecycle |
| `sensors` | Sensor readings, A/B health, quality, and fallback decisions |
| `maintenance` | Operational incidents, drift, battery health, and notifications |
| `analytics` | Trends, movement, battery analysis, and experimental wave estimates |
| `shared` | Stable value types and contracts used across contexts |

These boundaries describe modules within one deployment. Services will only be
extracted when operational evidence justifies the additional infrastructure.

## Layers and dependency rules

| Layer | Location | Responsibility |
|---|---|---|
| Domain | `apps/api/app/domain/` | Invariants, value types, and pure analysis rules |
| Application | `apps/api/app/application/` | Use cases, orchestration, and ports |
| Inbound adapters | `apps/api/app/adapters/http/` | FastAPI routes, request validation, and response mapping |
| Outbound adapters | `apps/api/app/adapters/postgres/`, `prometheus/`, `opentelemetry/`, `webhook/` | Persistence, metrics, tracing, and external notifications |
| Composition | `apps/api/app/composition/` | Dependency wiring and application construction |
| Workers | `apps/api/app/workers/` | Durable telemetry and maintenance job consumers |

Domain contexts depend on their own context and shared domain contracts. They
do not depend on FastAPI, SQLAlchemy, or HTTP schemas. Application services
depend on domain rules and ports; the composition root connects those ports to
adapters. HTTP routers do not access repositories directly.
Application services also remain independent of HTTP frameworks, validation
libraries, database drivers, observability SDKs, and HTTP clients; architecture
tests guard these boundaries.

Application contexts are checked for cross-context dependencies. Telemetry
also has a narrowly enumerated dependency on sensor domain snapshots: batch
ingestion constructs validated, family-specific snapshots and reads their
typed measurements for persistence and metrics. An architecture test keeps
that list explicit so new dependencies cannot slip in unnoticed.

## Persistence and operations

PostgreSQL adapters own SQLAlchemy entities, sessions, repositories, and
persistence mapping. Alembic migrations are applied before API tests and in the
container startup workflow. The API and workers use separate application ports
for their read and job-lifecycle operations.

Maintenance notifications use a durable outbox and a generic HTTP webhook
adapter. Prometheus receives bounded-cardinality application metrics; optional
OpenTelemetry tracing exports through OTLP HTTP. Structured HTTP logs go to
stdout for collection by the deployment platform.

## Azure deployment shape

The planned Azure environment uses AKS for containers, ACR for images, private
Azure Database for PostgreSQL for persistence, and Key Vault with Workload
Identity for secrets. Terraform defines the infrastructure; Helm packages the
applications; Argo CD reconciles Kubernetes resources. Azure Monitor, Log
Analytics, Managed Prometheus, and Managed Grafana provide cloud observability.

Cost-bearing environments are not provisioned automatically. A deployed
recovery drill and measured RPO/RTO remain operational work for a future Azure
environment.

## Architecture verification

The API test suite checks domain and application dependency boundaries, port
contracts, adapter wiring, and HTTP delegation. CI also compiles the Python
sources, runs API and worker tests, builds the containers, validates
observability rules, and exercises PostgreSQL backup and restore in an isolated
environment.

Related guides: [API](api.md), [local operations](operations.md),
[security](security.md), and [disaster recovery](disaster-recovery.md).
