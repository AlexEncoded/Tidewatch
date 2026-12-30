# Chart de Helm de Tidewatch

[English](README.md) | [Español](README.es.md)

Chart para desplegar el frontend, la API y el simulador de boyas en AKS o en
un clúster Kubernetes local.

## Requisito

Debe existir un Secret con la URL de PostgreSQL:

```bash
kubectl create secret generic tidewatch-database \
  --from-literal=DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/tidewatch'
```

En producción, este Secret será sustituido por Azure Key Vault y Workload
Identity. No se deben guardar credenciales en `values.yaml`.

El chart incluye una integración opcional con Secrets Store CSI Driver. Para
usarla, instala previamente el driver y habilita el bloque con los valores de
Key Vault:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set workloadIdentity.enabled=true \
  --set workloadIdentity.clientId=<USER_ASSIGNED_IDENTITY_CLIENT_ID> \
  --set keyVault.enabled=true \
  --set keyVault.name=<KEY_VAULT_NAME> \
  --set keyVault.tenantId=<TENANT_ID> \
  --set keyVault.databaseSecretName=database-url
```

La opción sincroniza el secreto `DATABASE_URL` con el Secret Kubernetes que
consume la API; cuando está activa, la API lee el fichero montado para evitar
depender de que el Secret exista antes del primer arranque. Permanece
desactivada por defecto y requiere validar el acceso en un AKS real antes de
usarla en producción.
Al activar Key Vault, el chart asocia automáticamente la ServiceAccount de
Workload Identity al pod de la API.

Para activar Workload Identity en el API, usa el `client_id` de la salida
`tidewatch_api_workload_identity_client_id` de Terraform:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set workloadIdentity.enabled=true \
  --set workloadIdentity.clientId=<USER_ASSIGNED_IDENTITY_CLIENT_ID>
```

## Instalar

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --namespace tidewatch \
  --create-namespace
```

## Prueba local con Kubernetes de Docker Desktop

Ejecuta estos comandos desde la raíz del repositorio. Usa un despliegue de
PostgreSQL desechable y sin volumen persistente; no lo uses con datos reales.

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

En otra terminal, comprueba la página y el proxy de la API en
`http://localhost:8080` y `http://localhost:8080/api/v1/buoys`.

Para usar imágenes de ACR:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set api.image.repository=<ACR_NAME>.azurecr.io/tidewatch-api \
  --set api.image.tag=<IMAGE_TAG> \
  --set worker.image.repository=<ACR_NAME>.azurecr.io/tidewatch-worker \
  --set worker.image.tag=<IMAGE_TAG>
```

El Ingress está desactivado por defecto. Para activarlo cuando exista un
controller compatible:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set ingress.enabled=true \
  --set ingress.className=nginx \
  --set ingress.host=tidewatch.example.com
```

La estimación experimental de oleaje usa `api.waveImuHeightFactor` para
convertir la variabilidad vertical de la IMU. Su valor por defecto es `0.1`;
ajústalo solo con datos de calibración de la boya y mantén documentado el
valor usado en cada entorno.

Las alertas de frescura de sensores son opcionales. Configura la antigüedad
máxima por familia en segundos en los valores del API; por ejemplo:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set-json 'api.sensorStalenessThresholdsSeconds={"temperature":300,"ph":1800}'
```

Las familias omitidas no generan alertas de lecturas obsoletas. El chart pasa
el mapa al API como JSON mediante `SENSOR_STALENESS_THRESHOLDS_SECONDS`.

Las trazas OpenTelemetry están desactivadas por defecto. Para exportar las
peticiones del API y los trabajos del worker a un colector OTLP/HTTP accesible
desde ambos pods, configura:

```bash
helm upgrade --install tidewatch ./helm/tidewatch \
  --set opentelemetry.enabled=true \
  --set opentelemetry.tracesEndpoint=http://otel-collector:4318/v1/traces
```

El API y el worker de cola usan nombres de servicio distintos por defecto; se
pueden cambiar con `api.otelServiceName` y
`telemetryQueueWorker.otelServiceName`.
