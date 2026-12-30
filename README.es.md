# Tidewatch

[English](README.md) | [Español](README.es.md)

> Plataforma cloud-native para supervisar redes de boyas oceánicas autónomas,
> procesar telemetría y detectar anomalías marítimas en tiempo casi real.

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)](#integración-y-entrega)
[![Cloud](https://img.shields.io/badge/Cloud-Microsoft%20Azure-0078D4?logo=microsoftazure&logoColor=white)](#arquitectura)
[![Runtime](https://img.shields.io/badge/Runtime-AKS-326CE5?logo=kubernetes&logoColor=white)](#arquitectura)
[![IaC](https://img.shields.io/badge/IaC-Terraform-844FBA?logo=terraform&logoColor=white)](#arquitectura)

## Resumen

Tidewatch centraliza la información de una flota de boyas instrumentadas que
recogen oleaje, temperatura, salinidad, presión y posición. La plataforma
recibe telemetría, la valida, identifica lecturas anómalas y presenta el estado
operativo de la red a los equipos de oceanografía y mantenimiento.

El producto de negocio es deliberadamente acotado. El foco del repositorio está
en construir una plataforma reproducible, segura y observable capaz de llevar
una señal desde el dispositivo hasta una operación en producción.

## Capacidades actuales

- API para registrar boyas y la suite oceanográfica, meteorológica, de movimiento
  y acústica submarina.
- Persistencia PostgreSQL con migraciones Alembic.
- Simulador de telemetría de boyas.
- Análisis de media, rango, tendencia y anomalías.
- Alertas derivadas y alertas persistidas con resolución.
- Ubicación, estado operativo y última comunicación de cada boya.
- Actualización validada de posición para soportar movimiento futuro de las boyas.
- Histórico temporal de posiciones para reconstruir desplazamientos.
- Análisis experimental de distancia recorrida, desplazamiento y velocidad media.
- Detección operativa de deriva anómala en la cola de mantenimiento.
- Exportación CSV de posiciones para análisis offline y futuros pipelines ML.
- Exportación CSV de posiciones de una boya o de toda la flota.
- Presión en kPa como base para el cálculo experimental de altura de ola.
- Estimación experimental de altura de ola a partir de variación de presión.
- Clasificación operativa inicial del estado del mar.
- Salinidad en PSU para enriquecer la telemetría oceanográfica.
- Canales redundantes A/B y endpoint de comparación de salud de sensores.
- Identificación A/B de baterías y comparación de salud energética redundante.
- Metadatos básicos de calidad (`good`, `suspect`, `invalid`) por lectura.
- Las lecturas `invalid` se conservan para auditoría y se excluyen de análisis.
- Las últimas lecturas inválidas generan incidencias de mantenimiento.
- Las últimas lecturas sospechosas generan avisos preventivos de mantenimiento.
- Resumen acumulado de calidad disponible por boya.
- Ingestión de telemetría por lotes para preparar el flujo continuo desde las boyas.
- Telemetría de batería y avisos de carga baja para mantenimiento.
- Sensores ambientales y oceanográficos redundantes A/B: IMU, luz, viento,
  corrientes, turbidez, oxígeno disuelto, pH, conductividad, clorofila-a,
  lluvia, humedad y meteorología.
- Altímetro acústico, metadatos GNSS y sensor acústico submarino con métricas,
  simulación, diagnóstico y paneles Grafana.
- Endpoint experimental de fusión GNSS/IMU para estimar altura de ola.
- Cola operativa de incidencias para mantenimiento.
- Visualización de trayectorias recientes y exportación desde el frontend.
- Métricas Prometheus y dashboard Grafana.
- Chart Helm, aplicación Argo CD y políticas base de Kubernetes.
- Infraestructura Azure preparada con Terraform.

## Dirección del proyecto

Tidewatch crecerá por iteraciones pequeñas. Cada nueva capacidad deberá aportar
valor a la operación de las boyas y, al mismo tiempo, mejorar la plataforma:
reproducibilidad, seguridad, observabilidad, resiliencia o automatización.

La infraestructura Azure está definida como código, pero los recursos con coste
(PostgreSQL Flexible Server y AKS) no se despliegan automáticamente durante
esta fase de aprendizaje.

## Roadmap y TODO

### Próximos pasos

- [x] Validar el chart Helm con `helm lint` y renderizarlo en CI.
- [x] Desplegar y comprobar el chart en Kubernetes local de Docker Desktop.
- [x] Preparar la base Azure Key Vault + Workload Identity en Terraform y Helm.
- [x] Añadir integración opcional de Secrets Store CSI al chart Helm.
- [ ] Validar el acceso CSI en un AKS desplegado.
- [x] Exigir CI/seguridad en verde para publicar manualmente en ACR y actualizar las referencias GitOps de dev a imágenes inmutables.
- [ ] Desplegar AKS `dev` con aprobación explícita.
- [x] Añadir mapa operativo de boyas al frontend.
- [x] Crear tests de carga para la ingesta batch.

### Evolución de la plataforma

- [x] Añadir soporte inicial para sensores duplicados A/B.
- [x] Modelar calidad básica y procedencia por canal de cada lectura.
- [x] Añadir salinidad y primera estimación experimental de oleaje derivada de presión.
- [x] Mostrar condiciones oceánicas y estado del mar en el frontend.
- [x] Añadir batería y cola interna de mantenimiento.
- [x] Añadir posición dinámica simulada y actualización desde telemetría batch.
- [x] Persistir y consultar el histórico de posiciones de cada boya.
- [x] Añadir análisis experimental de movimiento y deriva.
- [x] Generar incidencias configurables cuando una boya deriva demasiado rápido.
- [x] Exportar el histórico de posiciones para análisis offline.
- [x] Exportar snapshots CSV de posiciones de toda la flota.
- [x] Comparar baterías A/B y detectar unidades energéticas degradadas.
- [x] Exponer deriva y salud energética en Prometheus, alertas y Grafana.
- [x] Incorporar tracing OpenTelemetry opcional para la API.
- [ ] Calibrar el oleaje con datos reales.
- [x] Exponer una estimación experimental de oleaje combinando GNSS e IMU.
- [x] Añadir metadatos GNSS de altitud, velocidad, HDOP y satélites.
- [x] Soportar lotes de batería A/B en la ingesta de telemetría.
- [x] Procesar telemetría de forma asíncrona con jobs durables y reintentos.
- [x] Incorporar notificaciones externas de mantenimiento mediante webhook.
- [ ] Añadir entornos `staging` y `production`.
- [ ] Implementar blue/green o canary deployments.
- [x] Probar backups y restauraciones PostgreSQL de extremo a extremo en CI.
- [ ] Probar recuperación desde almacenamiento remoto en un entorno desplegado
  y medir RPO/RTO operativos.
- [x] Introducir load tests para la ingesta.
- [x] Añadir un escenario controlado de chaos engineering para discrepancia A/B.
- [ ] Medir métricas DORA y coste por entorno.

### Futuro experimental: datos y ML

- [ ] Acumular histórico suficiente de las boyas.
- [x] Generar datasets sintéticos y etiquetados de temperatura para probar
  herramientas de datos; no son mediciones operativas.
- [x] Generar filas CSV sintéticas en flujo acotado y reemplazar archivos
  mediante escritura atómica.
- [x] Ejecutar generación, ventanas y evaluación CPU con un único comando
  local reproducible.
- [x] Crear ventanas cronológicas de predicción sin fuga de datos sintéticos.
- [x] Procesar lecturas sintéticas ordenadas en flujo, con historial acotado por
  boya/canal, reinicio ante huecos de cadencia y reemplazo atómico del archivo.
- [x] Evaluar predictores deterministas de referencia en CPU con métricas
  train/validation (MAE/RMSE) antes de elegir un modelo entrenado.
- [x] Procesar datos recientes de la API mediante ventanas continuas con
  historial acotado por boya/canal, deduplicación al reiniciar y reinicio ante
  huecos o lecturas no válidas.
- [ ] Distribuir trabajos entre workers.
- [x] Ajustar un modelo lineal experimental de un retardo en CPU con ventanas
  sintéticas train y compararlo con referencias en validation.
- [x] Calcular huellas de los artefactos de ventanas y experimentos CPU para
  comparar ejecuciones locales reproducibles.
- [x] Evaluar ventanas JSONL en pasadas de memoria acotada y detectar cambios
  concurrentes, cadencia incorrecta y desfase de horizonte.
- [x] Separar el error de predicción entre objetivos normales y anomalías
  sintéticas inyectadas.
- [ ] Levantar GPUs en Azure solo cuando el experimento lo justifique.
- [x] Versionar localmente datasets sintéticos, ventanas, resultados de modelos
  e informes con identificadores de esquema, hashes y manifiestos de
  experimento; el registro central sigue pendiente.

## Arquitectura

```text
Simuladores / Boyas
        │
        ▼
      API ───────────────► PostgreSQL Flexible Server
        │
        ▼
     Worker ─────────────► Alertas y anomalías
        │
        ▼
   Frontend operativo

GitHub Actions → Azure Container Registry → Argo CD → Azure Kubernetes Service
                                                        │
                         Azure Monitor · Log Analytics · Managed Grafana
```

### Servicios principales

| Área | Servicio o tecnología |
|---|---|
| Aplicación | Frontend, API y worker en contenedores |
| Cloud | Microsoft Azure |
| Compute | Azure Kubernetes Service (AKS) |
| Imágenes | Azure Container Registry (ACR) |
| Datos | Azure Database for PostgreSQL - Flexible Server |
| Secretos | Azure Key Vault y Workload Identity |
| Infraestructura | Terraform y Azure Resource Manager |
| Entrega | GitHub Actions, Helm y Argo CD |
| Observabilidad | Azure Monitor, Log Analytics, Prometheus y Grafana |
| Seguridad | Microsoft Entra ID, Trivy, Kyverno y Defender for Cloud |

## Estructura del repositorio

```text
apps/             Aplicaciones de Tidewatch
terraform/        Infraestructura de Azure por entorno
kubernetes/       Manifiestos base y overlays de AKS
helm/             Charts de despliegue
argocd/            Configuración GitOps
observability/    Métricas, logs, dashboards y alertas
security/         Políticas y análisis de seguridad
load-tests/       Pruebas de carga de la ingesta
chaos/            Experimentos de resiliencia
scripts/          Automatización operativa
runbooks/         Procedimientos de operación
postmortems/      Análisis de incidentes
docs/             Documentación pública
```

## Integración y entrega

Cada cambio deberá atravesar, como mínimo:

1. Linting, tests y validación de contratos.
2. Análisis estático y detección de secretos.
3. Construcción y escaneo de imágenes.
4. Despliegue en desarrollo y smoke tests.
5. Promoción controlada a staging y producción.

La infraestructura se tratará como código y los despliegues de Kubernetes se
gestionarán mediante GitOps.

## Continuous integration

GitHub Actions valida automáticamente la API, ejecuta los tests, compila el
código Python, construye las imágenes Docker y valida la configuración de
Terraform para `dev`.

También se ejecutan análisis de secretos, configuración y vulnerabilidades con
Gitleaks y Trivy.

La configuración de Helm y Kustomize también se renderiza automáticamente en
CI para detectar errores de despliegue antes de llegar a AKS.

## Puesta en marcha local

Requisitos iniciales:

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

La configuración específica de cada entorno y las credenciales deben inyectarse
desde el entorno de ejecución. No se almacenan secretos en el repositorio.

## Documentación

- [Arquitectura](docs/architecture.es.md)
- [API](docs/api.es.md)
- [Datasets sintéticos de temperatura](docs/synthetic-temperature-datasets.es.md)
- [Operación local](docs/operations.es.md)
- [Infraestructura Azure](terraform/README.es.md)
- [Seguridad](docs/security.es.md)
- [Disaster recovery](docs/disaster-recovery.es.md)
- [Runbook: boya silenciosa](runbooks/buoy-silent.es.md)
- [Pruebas de carga](load-tests/README.es.md)
- [Experimentos de resiliencia](chaos/README.es.md)
- [Postmortems](postmortems/)

## Estado del proyecto

Fase actual: **fundación de plataforma y flujos de datos experimentales
reproducibles**. La API, el worker simulador, la observabilidad y la cola de
mantenimiento cubren la suite de sensores prevista en primera fase. Los
siguientes pasos incluyen acumular datos de campo para calibrar sensores y
completar simulacros de recuperación que requieren despliegue; Azure sigue
requiriendo aprobación explícita.

## Licencia

Pendiente de definir.
