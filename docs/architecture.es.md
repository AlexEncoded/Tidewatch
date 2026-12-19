# Arquitectura de Tidewatch

[English](architecture.md) | [Español](architecture.es.md)

Tidewatch es un monolito modular que recibe telemetría de boyas, evalúa la salud
de los sensores y facilita las operaciones de mantenimiento. Sus capas están
separadas para poder probar las reglas de dominio de forma independiente, sin
multiplicar despliegues.

## Vista general

```text
Boyas y simulador
       │ lotes de telemetría
       ▼
API HTTP ───────────────► PostgreSQL
   │                         ▲
   ├── casos de uso de sensores y flota
   ├── analytics y mantenimiento
   └── Prometheus / OpenTelemetry
                             │
                       trabajos durables
                             │
                             ▼
                        Workers
                             │
                 webhooks de mantenimiento

GitHub Actions → ACR → Argo CD → AKS
                                │
                 Azure Database for PostgreSQL
```

Terraform define la infraestructura Azure; Helm y Argo CD gestionan el
empaquetado y el despliegue. Un entorno real `dev` sigue sujeto a aprobación;
el runtime validado actualmente es el de desarrollo local y CI.

## Flujo de telemetría

La boya envía lecturas con su instante de medición, procedencia de dispositivo
y sensor, canal A/B y metadatos de calidad. El adaptador HTTP valida la
petición y la convierte en un comando de aplicación. Los casos de uso construyen
snapshots de dominio validados y usan puertos de salida para guardar lecturas y
publicar métricas dentro de una unidad de trabajo.

```text
Boya → schema HTTP → caso de uso → snapshots de dominio
                                     │
                                     ├── adaptador PostgreSQL
                                     ├── adaptador de métricas
                                     └── casos de uso de mantenimiento
```

Con `TELEMETRY_INGESTION_MODE=queued`, la API guarda el lote validado como un
trabajo durable en PostgreSQL y responde `202 Accepted`. Los workers reclaman
trabajos mediante leases, reintentan fallos transitorios con backoff acotado y
guardan las lecturas y la finalización del trabajo de forma atómica. La ingesta
síncrona sigue siendo el modo predeterminado.

## Monolito modular y contextos delimitados

| Contexto | Responsabilidad |
|---|---|
| `fleet` | Boyas, dispositivos físicos, identidad, estado y ubicaciones |
| `telemetry` | Ingesta por lotes, procedencia y ciclo de vida de trabajos |
| `sensors` | Lecturas, salud A/B, calidad y decisiones de fallback |
| `maintenance` | Incidencias, deriva, salud de batería y notificaciones |
| `analytics` | Tendencias, movimiento, análisis de batería y estimaciones experimentales de oleaje |
| `shared` | Tipos de valor y contratos estables entre contextos |

Estos límites organizan módulos dentro de un único despliegue. Solo se
extraerán servicios cuando exista evidencia operativa que justifique más
infraestructura.

## Capas y reglas de dependencias

| Capa | Ubicación | Responsabilidad |
|---|---|---|
| Dominio | `apps/api/app/domain/` | Invariantes, tipos de valor y reglas de análisis puras |
| Aplicación | `apps/api/app/application/` | Casos de uso, orquestación y puertos |
| Adaptadores de entrada | `apps/api/app/adapters/http/` | Rutas FastAPI, validación de peticiones y respuestas |
| Adaptadores de salida | `apps/api/app/adapters/postgres/`, `prometheus/`, `opentelemetry/`, `webhook/` | Persistencia, métricas, tracing y notificaciones externas |
| Composición | `apps/api/app/composition/` | Cableado de dependencias y construcción de la aplicación |
| Workers | `apps/api/app/workers/` | Consumidores de trabajos de telemetría y mantenimiento |

Los contextos de dominio dependen de su propio contexto y de contratos
compartidos. No dependen de FastAPI, SQLAlchemy ni schemas HTTP. Los servicios
de aplicación dependen de reglas de dominio y puertos; el punto de composición
conecta esos puertos con los adaptadores. Los routers HTTP no acceden
directamente a los repositorios.
Los servicios de aplicación también se mantienen independientes de frameworks
HTTP, librerías de validación, drivers de base de datos, SDKs de observabilidad
y clientes HTTP; los tests de arquitectura protegen estos límites.

Las dependencias entre contextos de aplicación se verifican en tests. Además,
telemetry tiene una dependencia estrictamente enumerada sobre snapshots del
dominio sensors: la ingesta por lotes construye snapshots validados por familia
y usa sus medidas tipadas para persistencia y métricas. Una prueba
arquitectónica mantiene explícita esa lista para que no se añadan dependencias
sin revisión.

## Persistencia y operación

Los adaptadores PostgreSQL gestionan entidades SQLAlchemy, sesiones,
repositorios y mapeo de persistencia. Alembic aplica migraciones antes de los
tests de API y durante el arranque de los contenedores. API y workers usan
puertos de aplicación separados para consultas y ciclo de vida de trabajos.

Las notificaciones de mantenimiento usan un outbox durable y un adaptador HTTP
genérico. Prometheus recibe métricas de aplicación con cardinalidad controlada;
OpenTelemetry opcional exporta tracing por OTLP HTTP. Los logs HTTP
estructurados se escriben en stdout para que los recoja la plataforma.

## Despliegue en Azure

El entorno Azure previsto usa AKS para los contenedores, ACR para las imágenes,
Azure Database for PostgreSQL privado para persistencia y Key Vault con
Workload Identity para secretos. Terraform define la infraestructura; Helm
empaqueta las aplicaciones y Argo CD reconcilia los recursos de Kubernetes.
Azure Monitor, Log Analytics, Managed Prometheus y Managed Grafana proporcionan
observabilidad cloud.

Los entornos con coste no se aprovisionan automáticamente. Un simulacro de
recuperación desplegado y la medición de RPO/RTO quedan pendientes para un
entorno Azure futuro.

## Verificación arquitectónica

La suite API comprueba límites entre dominios y aplicaciones, contratos de
puertos, cableado de adaptadores y delegación HTTP. CI también compila Python,
ejecuta tests de API y workers, construye contenedores, valida reglas de
observabilidad y prueba backup/restore PostgreSQL en un entorno aislado.

Guías relacionadas: [API](api.md), [operación local](operations.md),
[seguridad](security.md) y [disaster recovery](disaster-recovery.md).
