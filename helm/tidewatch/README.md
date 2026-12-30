# Tidewatch Helm chart

[English](README.md) | [Español](README.es.md)

Chart for deploying the frontend, API, and buoy simulator to AKS or a local
Kubernetes cluster.

## Requirement

A Secret containing the PostgreSQL URL must exist:

```bash
kubectl create secret generic tidewatch-database \
  --from-literal=DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/tidewatch'
```

In production, Azure Key Vault and Workload Identity will replace this Secret.
Do not store credentials in `values.yaml`.

The chart includes optional integration with the Secrets Store CSI Driver. To
use it, install the driver first and enable the block with the Key Vault
values:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set workloadIdentity.enabled=true \
  --set workloadIdentity.clientId=<USER_ASSIGNED_IDENTITY_CLIENT_ID> \
  --set keyVault.enabled=true \
  --set keyVault.name=<KEY_VAULT_NAME> \
  --set keyVault.tenantId=<TENANT_ID> \
  --set keyVault.databaseSecretName=database-url
```

This option syncs the `DATABASE_URL` secret with the Kubernetes Secret
consumed by the API. When enabled, the API reads the mounted file so it does
not depend on the Secret existing before its first startup. The option is
disabled by default; validate access in a real AKS cluster before using it in
production. When Key Vault is enabled, the chart automatically associates the
Workload Identity ServiceAccount with the API pod.

To enable Workload Identity for the API, use the
`tidewatch_api_workload_identity_client_id` Terraform output:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set workloadIdentity.enabled=true \
  --set workloadIdentity.clientId=<USER_ASSIGNED_IDENTITY_CLIENT_ID>
```

## Install

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --namespace tidewatch \
  --create-namespace
```

## Local Docker Desktop smoke test

Run these commands from the repository root. This uses a disposable PostgreSQL
deployment with no persistent volume; do not use it for real data.

```bash
docker build -t tidewatch/api:dev -f apps/api/Dockerfile apps/api
docker build -t tidewatch/worker:dev -f apps/worker/Dockerfile apps/worker
docker build -t tidewatch/frontend:dev -f apps/frontend/Dockerfile apps/frontend

kubectl create namespace tidewatch-local-dev
kubectl create deployment tidewatch-postgres \
  --namespace tidewatch-local-dev --image=postgres:16-alpine
kubectl set env deployment/tidewatch-postgres --namespace tidewatch-local-dev \
  POSTGRES_DB=tidewatch POSTGRES_USER=tidewatch POSTGRES_PASSWORD=tidewatch
kubectl expose deployment tidewatch-postgres --namespace tidewatch-local-dev \
  --port=5432 --target-port=5432 --name=tidewatch-postgres
kubectl rollout status deployment/tidewatch-postgres \
  --namespace tidewatch-local-dev --timeout=120s
kubectl create secret generic tidewatch-database \
  --namespace tidewatch-local-dev \
  --from-literal='DATABASE_URL=postgresql+psycopg://tidewatch:tidewatch@tidewatch-postgres:5432/tidewatch'

helm upgrade --install tidewatch ./helm/tidewatch \
  --namespace tidewatch-local-dev \
  --values ./helm/tidewatch/values-dev.yaml --wait --timeout 5m
kubectl port-forward --namespace tidewatch-local-dev \
  service/tidewatch-tidewatch-frontend 8080:80
```

In another terminal, check the page and its API proxy at `http://localhost:8080`
and `http://localhost:8080/api/v1/buoys`.

To use images from ACR:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set api.image.repository=<ACR_NAME>.azurecr.io/tidewatch-api \
  --set api.image.tag=<IMAGE_TAG> \
  --set worker.image.repository=<ACR_NAME>.azurecr.io/tidewatch-worker \
  --set worker.image.tag=<IMAGE_TAG>
```

Ingress is disabled by default. Enable it when a compatible controller is
available:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set ingress.enabled=true \
  --set ingress.className=nginx \
  --set ingress.host=tidewatch.example.com
```

Experimental wave estimation uses `api.waveImuHeightFactor` to convert
vertical IMU variability. Its default is `0.1`; adjust it only with buoy
calibration data and document the value used in each environment.

Sensor freshness alerts are optional. Set family-specific maximum ages in
seconds on the API chart values; for example:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set-json 'api.sensorStalenessThresholdsSeconds={"temperature":300,"ph":1800}'
```

Omitted families do not receive a stale-reading alert. The chart passes the
map to the API as JSON in `SENSOR_STALENESS_THRESHOLDS_SECONDS`.

OpenTelemetry traces are disabled by default. To export API request and worker
job spans to an OTLP/HTTP collector reachable by both pods, configure:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set opentelemetry.enabled=true \
  --set opentelemetry.tracesEndpoint=http://otel-collector:4318/v1/traces
```

The API and queue worker use separate service names by default; override them
with `api.otelServiceName` and `telemetryQueueWorker.otelServiceName`.
