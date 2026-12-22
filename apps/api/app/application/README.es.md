# Capa de aplicación

[English](README.md) | [Español](README.es.md)

Este paquete contiene los servicios de aplicación que coordinan los casos de
uso de Tidewatch. Dependen de puertos de entrada específicos de contexto y
llaman a servicios de dominio. Los adaptadores HTTP convierten los resultados
de aplicación y dominio en modelos de respuesta.

La dirección de dependencias prevista es:

```text
adaptadores HTTP/API -> servicios de aplicación -> servicios de dominio
                               ^
                               |
                       puertos de persistencia
```

Los servicios de aplicación no deben importar sesiones de SQLAlchemy, objetos
de FastAPI ni contratos HTTP de Pydantic. Las implementaciones de repositorio
satisfacen los protocolos estructuralmente, de modo que los casos de uso se
pueden probar sin PostgreSQL.

## Puertos por contexto

Los casos de uso de salud de sensores, batería e ingesta de telemetría están en
`sensors/`, junto con los puertos de gateway de ingesta específicos de cada
modalidad. `sensors/sensor_health_ports.py` define las familias de sensores A/B
admitidas, las comprobaciones persistidas y los contratos para guardar las
evaluaciones como instantáneas de dominio. Este contrato de consulta evita
pasar repositorios sin tipo al caso de uso. Los repositorios de SQLAlchemy
satisfacen los contratos estructuralmente; la capa de aplicación no depende de
ellos ni de modelos de respuesta HTTP.

Los casos de uso del ciclo de vida de flota, dispositivos y ubicaciones están
en `fleet/`, con contratos generales en `fleet/ports.py` y contratos de
dispositivos en `fleet/device_ports.py`. Los demás puertos incluyen:

- batería: `sensors/battery_ports.py`;
- calidad de lecturas: `telemetry/quality_ports.py`;
- anomalías de temperatura y alertas: `maintenance/alert_ports.py`;
- telemetría duradera, colas, métricas y unidad de trabajo:
  `telemetry/ports.py`;
- lecturas de mantenimiento, declaradas localmente sobre instantáneas de
  dominio: `maintenance/ports.py`;
- análisis de presión, temperatura y olas entre contextos:
  `analytics/ports.py`;
- disponibilidad y preparación de la base de datos: `system/ports.py`, con el
  caso de uso de preparación en `system/health.py`.

El gateway compuesto de ingesta de telemetría se agrupa en
`telemetry/ports.py`, junto con sus contratos de cola, transacción y métricas.
`WaveAnalysisMetrics` publica resultados de análisis mediante un puerto de
salida que implementa el adaptador Prometheus fuera de la ruta HTTP. Las
métricas de batería y movimiento de mantenimiento se publican mediante
`MaintenanceMetrics`, también implementado por ese adaptador.

Las solicitudes de notificación de mantenimiento combinan la evaluación de
flota y la incorporación de trabajos a la cola duradera en un caso de uso. El
servicio de aplicación construye un payload estable, aplica idempotencia y
encola los trabajos a partir de incidencias de dominio. El adaptador HTTP
convierte los conflictos de idempotencia; las consultas de estado también
pasan por aplicación antes de devolver la instantánea del trabajo o el
resultado de trabajo inexistente. `MaintenanceNotificationTransport` es el
puerto de entrada del transporte; la API tiene un puerto de almacenamiento
para encolar y consultar, y el worker tiene otro para reclamar, completar y
reintentar trabajos. La raíz de composición del runtime proporciona al worker
su puerto, transporte, destino y configuración de reintentos.

Los dos handlers obtienen la política común de reintentos desde
`application/shared/job_retry.py`; el cálculo puro reside en
`domain/shared/retry.py`. Los workers dependen de contratos de aplicación y no
importan módulos del dominio directamente.

La antigua fachada genérica `ports.py` se eliminó: cada módulo de puertos
específico de contexto es el contrato canónico. Una prueba de arquitectura
impide que los contextos de aplicación se importen entre sí y exige un grafo
de dependencias acíclico. El intercambio entre contextos usa instantáneas de
dominio y puertos de aplicación locales; los contratos de métricas compartidos
están en `application/shared/metrics.py`.

Otra salvaguarda comprueba las importaciones desde contextos de aplicación
hacia dominios. Ahora cada contexto de aplicación depende solo de su propio
dominio y de contratos compartidos. La ingesta por lotes de telemetría crea
instantáneas de sensores mediante un puerto de fábrica compartido; la
implementación pertenece a la aplicación de sensores, y el adaptador PostgreSQL
despacha las escrituras por familia y verifica que cada instantánea corresponda
a la familia declarada.

La ingesta por lotes compone casos de uso de telemetría acotados:
`sensor_ingestion.py` construye y persiste las familias del catálogo,
`location_ingestion.py` trata la persistencia GNSS y el movimiento, y
`battery_ingestion.py` las lecturas físicas de batería. `device_ingestion.py`
valida la pertenencia del dispositivo y sus canales, y registra el heartbeat.
`device_health_metrics.py` publica desfase de reloj, runtime y métricas de comunicaciones;
`queued_ingestion.py` gestiona el encolado durable y la idempotencia.
`batch_ingestion.py` elige entre procesamiento síncrono o en cola, traduce
errores de aplicación y agrega los conteos por familia.

## Flota y sensores

El registro de dispositivos coordina la existencia de la boya, la unicidad de
dominio, la persistencia y la publicación de heartbeat mediante los puertos
`DeviceRegistry` y `FleetMetrics`. Las actualizaciones de estado validan la
existencia de la boya y la pertenencia del dispositivo antes de devolver la
instantánea a HTTP. El listado y las consultas de salud también comprueban la
existencia de la boya antes de cargar dispositivos o resumir heartbeats. Las
actualizaciones de ubicación publican el movimiento calculado junto con las
coordenadas persistidas y el resultado del análisis; tras registrar una boya,
la capa de aplicación publica su heartbeat inicial.

Las lecturas de salud y las escrituras de comprobaciones persistidas usan
`sensors/sensor_health_ports.py`. El caso persistente valida la boya, evalúa las
lecturas, publica el resultado mediante `SensorHealthMetrics` y lo guarda por
el gateway de comprobaciones. La consulta no persistente comparte la evaluación
y las métricas, pero no almacena una comprobación.

Los gateways de ingesta están agrupados por familia de medición:

- luz ambiental: `sensors/ambient_light_ports.py`;
- IMU: `sensors/motion_ports.py`;
- viento y corriente marina: `sensors/flow_ports.py`;
- temperatura del agua, presión y salinidad: `sensors/marine_water_ports.py`;
- altímetro acústico y eco subacuático:
  `sensors/acoustic_sensor_ports.py`;
- turbidez, oxígeno disuelto, pH, conductividad y clorofila A:
  `sensors/water_quality_ports.py`;
- lluvia, humedad, temperatura del aire y presión atmosférica:
  `sensors/weather_ports.py`.

Los contratos de salud, calidad y análisis entre sensores viven en módulos de
puertos específicos de contexto. La ingesta de cada familia valida la boya,
persiste la instantánea y publica heartbeat y métricas mediante la capa de
aplicación. IMU publica cada eje de aceleración y velocidad angular; viento
publica sus dos métricas; corriente marina, velocidad y dirección; altímetro
acústico, profundidad; y eco subacuático, intensidad de eco. La ingesta de
batería coordina además la validación del dispositivo físico y su heartbeat.

La clasificación de incidencias de mantenimiento se divide en servicios de
aplicación para salud de sensores, calidad de lectura y salud de baterías
redundantes, y reglas de dominio para el estado operativo. El caso de uso
coordina lecturas de repositorio, publica métricas por su puerto de salida y
devuelve incidencias de dominio para que la ruta las convierta a HTTP.
`evaluate_maintenance_buoy` coordina estos servicios para una boya y devuelve
los contratos de incidencias y los valores que necesita el adaptador de
métricas, sin depender de FastAPI ni SQLAlchemy.
La evaluación de calidad de mantenimiento comprueba la lectura más reciente de
cada familia del catálogo en ambos canales redundantes y reutiliza las muestras
crudas recogidas al evaluar la salud de sensores. El mismo catálogo guía la
ingesta directa y durable, por lo que las nuevas familias entran en estas
comprobaciones junto con su mapeo de ingesta, sin otra consulta a base de datos
por familia.

## Consultas y análisis

Los resúmenes de salud cargan instantáneas por `DeviceHealthReader` y delegan
al dominio el cálculo de antigüedad del heartbeat y el estado. Las consultas
de lecturas filtradas por canal comprueban primero la existencia de la boya.
También lo hacen las consultas de análisis de presión, movimiento, olas y
temperatura; HTTP convierte las boyas inexistentes en `404`.

La evaluación de salud de batería valida la boya, lee ambos canales y publica
métricas mediante puertos de aplicación. Las consultas de batería reciente e
historial validan la boya y la pertenencia del dispositivo físico antes de
leer telemetría. HTTP conserva las respuestas `404` establecidas para boyas
desconocidas y dispositivos ajenos. El análisis histórico comprueba la boya
antes de cargar muestras.

El análisis de olas valida la boya, carga datos IMU y de ubicación, calcula el
resultado y publica métricas mediante puertos de aplicación. La sincronización,
estimación y construcción de la instantánea final se delegan al dominio.

Las actualizaciones de observabilidad de la cola leen y publican su instantánea
mediante puertos de aplicación. Si la lectura no está disponible, incrementan
la métrica de fallos de recopilación antes de que el adaptador HTTP renderice
la salida Prometheus. Las consultas de estado de trabajos de telemetría también
pasan por aplicación antes de devolver la instantánea o un resultado de trabajo
inexistente.

Los resúmenes de toda la flota se consultan mediante aplicación y HTTP los
convierte al esquema público. El caso de uso de preparación comprueba la base de
datos mediante `DatabaseHealthReader`; la ruta HTTP solo transforma el
resultado en la respuesta de estado. Las consultas del historial de
ubicaciones, de toda la flota o de una boya, comparten la validación de rangos
temporales; HTTP devuelve `422` para rangos inválidos al generar exportaciones
CSV. El historial de comprobaciones de salud valida la existencia de la boya
antes de cargar los registros.
