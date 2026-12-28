# Referencia de la API

[English](api.md) | [Español](api.es.md)

La especificación completa está disponible en Swagger cuando la API está
levantada: <http://localhost:8000/docs>.

## Telemetría

Las lecturas ambientales de temperatura, presión y salinidad incluyen
`measured_at`, `sensor_channel` (`A` o `B`), `sensor_id`,
`firmware_version` y `quality` (`good`, `suspect` o `invalid`).
`sensor_id` y `firmware_version` son opcionales para conservar compatibilidad
con dispositivos antiguos. Los timestamps de medición sin desplazamiento
horario se interpretan como UTC en lecturas de sensores, batería, estado y
comunicación de dispositivos, y posiciones. Las lecturas de batería usan
`device_id` (`A` o `B`) y las posiciones usan `measured_at`.

Las lecturas `invalid` se conservan para auditoría, pero no participan en los
análisis de tendencia, oleaje ni generación de alertas.
El análisis experimental de oleaje utiliza únicamente lecturas `good`; las
`suspect` se mantienen para auditoría y revisión, pero no intervienen en la
estimación de altura ni de período.
`GET /api/v1/buoys/{id}/wave-analysis` devuelve estimaciones experimentales de
altura y período a partir del movimiento vertical de GNSS e IMU. No estima ni
publica dirección de ola: ese cálculo requiere señales direccionales y
validación que el contrato actual de telemetría no garantiza. Los requisitos
para habilitarlo están registrados en
[ADR-0002](decisions/0002-directional-wave-estimation.es.md).
Tampoco participan en la comparación de salud entre canales A/B; se utiliza la
última lectura no inválida disponible. Esta regla aplica a las familias
ambientales con `sensor_channel`, no a la batería, que tiene su propia
comparación por `device_id`.
La última lectura inválida de una familia de sensores genera además una
incidencia `invalid_reading` en la cola de mantenimiento.
La última lectura sospechosa genera una incidencia `suspect_reading` de
severidad `warning` para revisión preventiva.
Si una familia ambiental solo recibe datos de uno de sus canales, la salud
devuelve `missing_sensors` con el formato `familia:canal` y mantenimiento crea
una incidencia `missing_sensor_channel`.

| Método | Ruta | Propósito |
|---|---|---|
| `POST` | `/api/v1/buoys` | Registrar una boya |
| `GET` | `/api/v1/buoys` | Resumen de la flota |
| `POST` | `/api/v1/buoys/{id}/temperatures` | Registrar temperatura |
| `GET` | `/api/v1/buoys/{id}/temperatures` | Consultar temperatura por canal |
| `POST` | `/api/v1/buoys/{id}/pressures` | Registrar presión |
| `GET` | `/api/v1/buoys/{id}/pressures` | Consultar presión por canal |
| `GET` | `/api/v1/buoys/{id}/pressure-analysis` | Estimar oleaje y estado del mar |
| `POST` | `/api/v1/buoys/{id}/salinity` | Registrar salinidad |
| `GET` | `/api/v1/buoys/{id}/salinity` | Consultar salinidad por canal |
| `POST` | `/api/v1/buoys/{id}/battery` | Registrar batería |
| `POST` | `/api/v1/buoys/{id}/telemetry` | Ingerir un lote de telemetría no vacío |
| `GET` | `/api/v1/telemetry/jobs/{job_id}` | Consultar el estado de un lote en cola |
| `GET` | `/api/v1/buoys/{id}/battery` | Consultar última batería (`device_id` opcional) |
| `GET` | `/api/v1/buoys/{id}/battery/history` | Consultar histórico de batería por unidad |
| `GET` | `/api/v1/buoys/{id}/battery-analysis` | Estimar descarga y autonomía por unidad |
| `GET` | `/api/v1/buoys/{id}/battery-health` | Comparar baterías A/B |
| `GET` | `/api/v1/buoys/{id}/sensor-health` | Comparar canales A/B |
| `GET` | `/api/v1/buoys/{id}/devices/health` | Estado y heartbeat de unidades físicas |
| `POST` | `/api/v1/buoys/{id}/sensor-health/check` | Evaluar y persistir salud A/B |
| `GET` | `/api/v1/buoys/{id}/sensor-health/history` | Consultar histórico de salud |
| `GET` | `/api/v1/buoys/{id}/quality-summary` | Resumir calidad acumulada |
| `GET` | `/api/v1/maintenance/issues` | Consultar incidencias, incluida deriva |
| `POST` | `/api/v1/maintenance/notifications` | Encolar incidencias para el webhook configurado |
| `GET` | `/api/v1/maintenance/notifications/{job_id}` | Consultar el estado de una notificación |
| `GET` | `/api/v1/alerts/temperature` | Consultar anomalías de temperatura |
| `POST` | `/api/v1/alerts/temperature/evaluate` | Persistir anomalías actuales |
| `GET` | `/api/v1/alerts/temperature/stored` | Consultar alertas persistidas |
| `POST` | `/api/v1/alerts/temperature/{id}/resolve` | Resolver una alerta |

## Operación

| Método | Ruta | Propósito |
|---|---|---|
| `GET` | `/health` | Health check con acceso a base de datos |
| `GET` | `/metrics` | Métricas Prometheus |
| `GET` | `/api/v1/buoys/stale` | Boyas activas sin comunicación |
| `PATCH` | `/api/v1/buoys/{id}/status` | Cambiar estado operativo |
| `PATCH` | `/api/v1/buoys/{id}/location` | Actualizar coordenadas |
| `GET` | `/api/v1/buoys/{id}/locations` | Consultar histórico de posiciones (`limit`, `since`, `until`) |
| `GET` | `/api/v1/buoys/{id}/locations/export` | Exportar posiciones a CSV |
| `GET` | `/api/v1/locations/export` | Exportar posiciones de toda la flota a CSV |
| `GET` | `/api/v1/buoys/{id}/movement-analysis` | Estimar distancia y deriva |

Con `TELEMETRY_INGESTION_MODE=sync`, la respuesta de ingestión incluye `accepted_readings` y el desglose
`accepted_by_family` para confirmar cuántas lecturas de cada sensor se han
procesado. `accepted_by_family` siempre contiene todas las familias de
telemetría soportadas, aunque su contador sea `0`; una actualización que solo
incluya `location` no incrementa ninguna familia. El lote puede incluir
opcionalmente `location` para actualizar las
coordenadas de la boya en la misma operación. También puede incluir hasta dos
objetos `battery`, uno por `device_id` A/B; el formato antiguo de un único
objeto sigue siendo compatible. Un lote no puede repetir el mismo
`device_id` ni el mismo `sensor_channel` dentro de una familia ambiental.
Cada posición se conserva con su marca temporal para reconstruir
desplazamientos. `location` acepta además los campos opcionales
`velocity_east_mps`, `velocity_north_mps` y `velocity_up_mps` para conservar la
velocidad GNSS instantánea en los tres ejes. Los valores se incluyen en el
histórico de ubicaciones y se exponen como gauges `tidewatch_current_gnss_velocity_*_mps`;
los clientes antiguos pueden seguir omitiéndolos. Ambas exportaciones CSV de
ubicaciones incluyen altitud, velocidad, componentes este/norte/arriba, HDOP,
número de satélites e identificador del dispositivo cuando están disponibles.

Las unidades registradas también pueden incluir `device_runtime` en el lote,
con `cpu_usage_percent` y `memory_usage_percent` entre 0 y 100. El reporte
requiere `device_id`; sus valores se exponen como métricas Prometheus por unidad
física para alertas y gráficas de operación.
El objeto opcional `device_communications` acepta pérdida de paquetes en
porcentaje, latencia round-trip en milisegundos, RSSI en dBm y relación
señal/ruido en dB. Se asocia al `device_id` del lote y debe incluir al menos
una medida. RSSI admite de −150 a 0 dBm y SNR de −30 a 100 dB; las cuatro
medidas se publican como métricas Prometheus por boya y unidad física.

En modo `queued`, el mismo `POST` responde `202 Accepted` con `job_id`, estado
inicial `pending` y `status_url`; el encabezado `Location` contiene esa URL.
Consulta el endpoint de estado para seguir el trabajo hasta `completed` o
`failed`. Por seguridad, la respuesta de estado no incluye el payload recibido.

Las notificaciones de mantenimiento también responden `202 Accepted` y se
guardan en PostgreSQL antes de responder. Se pueden deduplicar enviando
`Idempotency-Key` (1–64 caracteres); reutilizar la misma clave con otro
contenido devuelve `409 Conflict`. Sin esa cabecera, solicitudes con el mismo
contenido se agrupan en ventanas de 15 minutos. El webhook recibe
`notification_idempotency_key` para que el consumidor pueda reconocer un reenvío
si el worker se interrumpe después de entregar el mensaje. Consulta
`status_url` para conocer `pending`, `processing`, `sent` o `failed` y el número
de intentos.
Los clientes deberían enviar `Idempotency-Key` (hasta 64 caracteres) y
reutilizarlo en las retransmisiones del mismo lote; la clave se limita a cada
boya y devuelve el job original si la petición se repite. Reutilizarla con un
lote distinto devuelve `409 Conflict`. Los valores `measured_at` generados por
defecto no hacen que un reintento del mismo cuerpo se considere distinto.

`/api/v1/maintenance/issues` acepta `drift_speed_mps` para configurar el límite
de velocidad media que dispara la incidencia `drift_detected`.

`/api/v1/maintenance/notifications` usa `MAINTENANCE_WEBHOOK_URL` para enviar
el listado actual de incidencias como JSON. Devuelve `503` si no hay webhook
configurado y `502` si el destino rechaza o no recibe la petición.

La salud energética se consulta con `battery-health?threshold=10`. Si ambas
unidades están disponibles, devuelve los porcentajes A/B, su diferencia y la
unidad sospechosa cuando supera el umbral. El endpoint de batería acepta
`device_id=A|B`; los registros antiguos se consideran de la unidad A por
compatibilidad. Las incidencias de batería baja identifican explícitamente la
unidad física afectada. Si solo una unidad aporta datos, mantenimiento recibe
la incidencia `missing_redundant_device` para la unidad ausente.

La salud de sensores se consulta con `/sensor-health`. La métrica
`tidewatch_sensor_channel_missing` identifica la familia y el canal sin
una lectura utilizable reciente; una ausencia se mantiene separada de una divergencia
entre lecturas disponibles. El parámetro `max_age_minutes` (30 por defecto)
define cuánto tiempo puede tener una lectura antes de considerarse ausente.
La evaluación persistente se solicita con `POST /sensor-health/check`; el
histórico se consulta con `GET /sensor-health/history?limit=50`.
Cada evaluación guarda también la decisión por familia: `average`,
`fallback_a`, `fallback_b` o `invalid`.
Cuando ambos canales están disponibles pero uno tiene mejor `quality`, la
decisión usa ese canal como fallback; si la calidad coincide, el sistema
promedia cuando el delta está dentro del umbral y marca `invalid` si lo supera.
La métrica Prometheus `tidewatch_sensor_health_decision` expone esa decisión
actual para dashboards y alertas.
Una decisión `invalid` mantenida activa durante cinco minutos dispara la alerta
crítica `TidewatchSensorDecisionInvalid`.
Las incidencias `degraded_sensor` incluyen el delta A/B, su unidad, la
tolerancia configurada y la decisión de canal cuando está disponible. Si las
lecturas divergen pero tienen la misma calidad, se indica que no se seleccionó
ningún canal; el sistema no atribuye la avería a A o B sin evidencia suficiente.
Cuando existe, la incidencia también incluye la última lectura `good` de cada
canal, con su valor y timestamp, aunque ya no esté dentro de la ventana usada
para evaluar la salud actual.

El resumen de cada boya también incluye las lecturas redundantes más recientes
como `latest_temperature_a`/`latest_temperature_b`,
`latest_pressure_a`/`latest_pressure_b` y `latest_salinity_a`/
`latest_salinity_b`. Los campos sin lectura son `null`. Para los campos
`latest_temperature`, `latest_pressure` y sus equivalentes, el resumen elige
el canal con mejor calidad (`good`, después `suspect`, después `invalid`) y
prefiere A en caso de empate. Así, una lectura válida de B queda visible como
valor principal si A está ausente o tiene peor calidad; ambas lecturas por canal
siguen disponibles para inspección. La batería no lleva `quality`: conserva A
como preferida cuando existe y usa B si A está ausente.
