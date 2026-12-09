# Guía de operación local

[English](operations.md) | [Español](operations.es.md)

## Inicio

Desde la raíz del repositorio:

```bash
docker compose up --build
```

Endpoints locales:

- Frontend: <http://localhost:8080>
- API: <http://localhost:8000>
- Swagger: <http://localhost:8000/docs>
- Métricas: <http://localhost:8000/metrics>

El simulador crea la boya configurada, registra una unidad física para cada
canal A/B y envía cada diez segundos mediciones sincronizadas de temperatura
del agua y del aire, presión del agua y atmosférica, profundidad del altímetro
acústico, intensidad de eco acústico submarino, salinidad, luz ambiental,
viento, corriente marina, turbidez, oxígeno disuelto, pH, conductividad,
clorofila-a, lluvia, humedad, IMU y posición GNSS, altitud, velocidad, HDOP y
número de satélites; también transmite batería, CPU, memoria, pérdida de
paquetes, latencia, RSSI y SNR para cada unidad. La luz ambiental sigue una
curva simple de día/noche UTC; la dirección y velocidad del viento y la
corriente varían ligeramente entre unidades redundantes. Las nuevas boyas del
simulador comienzan cerca de latitud 36 y longitud -5; las posiciones GNSS
añaden offsets aleatorios independientes de hasta 0,00002° por eje
(aproximadamente 2,2 m norte/sur y 1,8 m este/oeste en la latitud simulada).
Este jitter no representa el desplazamiento de la boya por las olas y no debe
usarse para inferir la dirección del oleaje. La altitud GNSS y la aceleración
vertical IMU comparten un componente de ola reproducible de 30 segundos para
probar el endpoint experimental de análisis. Con el intervalo predeterminado
de 10 segundos solo hay tres muestras nominales por período; usa ventanas de
prueba sintéticas más densas para evaluar el procesamiento de señal. Ninguna
de las salidas simuladas constituye evidencia de calibración de campo. El
simulador usa el endpoint de ingesta por lotes y funciona tanto con ingesta
síncrona como en cola; en modo cola muestra cada ID de trabajo devuelto.

Para generar una señal horizontal de prueba optativa, ejecuta, por ejemplo,
`python scripts/telemetry_simulator.py --wave-direction-degrees 120 --interval 1`.
El rumbo es la dirección sintética de propagación **hacia**, medida en sentido
horario desde el norte. El simulador sincroniza la velocidad horizontal con la
señal de elevación vertical y desactiva el jitter habitual de posición GNSS.
También emite componentes de velocidad GNSS este, norte y arriba derivados de
la trayectoria sintética. Estos datos solo preparan entradas para un futuro
procesamiento direccional: la API no estima dirección de ola a partir de ellos
y las velocidades generadas no sustituyen velocidades GNSS derivadas del
receptor ni una boya direccional de referencia. El modo direccional conserva
ocho decimales en las coordenadas para que las diferencias de posición de un
segundo no desaparezcan por redondeo; el modo aleatorio predeterminado mantiene
su precisión habitual.

Compose también inicia `telemetry-queue-worker` desde la imagen de la API. Este
proceso consulta la cola durable de PostgreSQL y se puede desactivar en Helm
con `telemetryQueueWorker.enabled=false`. El endpoint de lotes sigue siendo
síncrono con `TELEMETRY_INGESTION_MODE=sync`; Compose y Helm activan el modo en
cola, que responde `202 Accepted` con una cabecera `Location`. Consulta esa URL
para conocer el estado del trabajo; la respuesta nunca incluye el payload de
telemetría guardado. Para volver a la ingesta síncrona, define
`api.telemetryIngestionMode=sync` en Helm o la variable equivalente en Compose.
La duración del lease, el número de intentos y el intervalo de consulta del
worker son 300 segundos, cinco intentos y dos segundos, respectivamente; se
configuran con `TELEMETRY_JOB_LEASE_SECONDS`,
`TELEMETRY_JOB_MAX_ATTEMPTS` y `TELEMETRY_JOB_POLL_SECONDS`.
En Helm, escala el procesamiento con `--set telemetryQueueWorker.replicas=3`;
los bloqueos de filas de PostgreSQL permiten que las réplicas reclamen trabajos
distintos. La suite API comprueba en CI reclamaciones simultáneas contra
PostgreSQL.

El mismo worker entrega webhooks de mantenimiento encolados en PostgreSQL. Las
entregas fallidas se reintentan con backoff exponencial; tras cinco intentos el
trabajo pasa a `failed` (se puede cambiar con
`MAINTENANCE_NOTIFICATION_MAX_ATTEMPTS`). Cada trabajo tiene un lease de 30
segundos por defecto (ajustable con
`MAINTENANCE_NOTIFICATION_LEASE_SECONDS`, mínimo 10 segundos) para que otro
worker pueda recuperarlo tras una caída. Los receptores del webhook deberían
deduplicar con `notification_idempotency_key`, ya que una caída después de que
el servicio remoto acepte la solicitud puede provocar su reenvío. La API guarda
el payload del webhook y el estado de entrega, pero nunca guarda su URL; el
worker obtiene `MAINTENANCE_WEBHOOK_URL` de su entorno.

Inicia el simulador desde la raíz del repositorio con:

```bash
python scripts/telemetry_simulator.py
```

Usa `--once` para una prueba rápida o `--buoy-id` para enviar datos a una boya
existente.

## Monitorización de disponibilidad

Prometheus consulta el endpoint `/metrics` de la API. La alerta
`TidewatchApiTargetUnavailable` se activa si el target `tidewatch-api` lleva
un minuto sin responder; revisa la salud de la API y el contenedor, así como
la página de targets de Prometheus, antes de interpretar reglas de
disponibilidad basadas en solicitudes. Los gauges
`tidewatch_buoy_last_seen_timestamp_seconds` y
`tidewatch_device_last_seen_timestamp_seconds` contienen timestamps Unix de la
telemetría recibida más recientemente, no el instante de medición indicado por
el dispositivo. Así, las lecturas retrasadas o reproducidas no hacen que una
unidad silenciosa parezca disponible. Al arrancar la API, los gauges se
restauran a partir de los últimos timestamps persistidos en la base de datos;
una unidad registrada sin telemetría empieza en `0`.

Las reglas de recording `tidewatch:buoy_availability_ratio5m` y
`tidewatch:device_availability_ratio5m` muestran actividad reciente. Sus
equivalentes `*_ratio30d` miden el objetivo de disponibilidad del 99,99% de los
últimos 30 días, o del período observado si Prometheus lleva menos de 30 días
recogiendo la serie. Una unidad cuenta como disponible mientras su última
recepción tenga menos de 30 segundos; la consulta de 30 días muestrea la
disponibilidad con resolución de un minuto. Las alertas
`TidewatchBuoyAvailabilityBelowTarget` y
`TidewatchDeviceAvailabilityBelowTarget` se activan cuando la proporción de 30
días queda por debajo del 99,99% durante cinco minutos. La alerta
`TidewatchBuoySilent`, independiente, usa un umbral de silencio de 30 minutos.
Al investigar estas alertas, revisa `/metrics` de la API y las evaluaciones de
reglas de Prometheus. El dashboard también muestra el presupuesto de error
restante: un objetivo del 99,99% permite aproximadamente 4,32 minutos de
indisponibilidad en una ventana de 30 días.

Para diagnosticar el reloj de un dispositivo,
`tidewatch_device_clock_offset_seconds` indica el timestamp de medición más
nuevo menos su hora de recepción en la API. La alerta `TidewatchDeviceClockSkew`
se activa cuando el valor absoluto supera dos minutos durante cinco minutos.
El retraso de entrega puede influir en el desfase; revisa la red y la cola antes
de cambiar el reloj del dispositivo.

Cada dispositivo físico puede incluir `device_runtime` en su lote de
telemetría. Los gauges de CPU y memoria se etiquetan por boya, dispositivo y
canal redundante. `TidewatchDeviceHighCpu` y `TidewatchDeviceHighMemory` avisan
si alguno de los recursos supera el 90% durante cinco minutos; revisa los
paneles del dispositivo antes de degradarlo o reiniciarlo.

Los informes de salud de comunicaciones pueden incluir pérdida de paquetes y
latencia round-trip. `TidewatchDevicePacketLoss` avisa por encima del 5% de
pérdida, y `TidewatchDeviceHighNetworkLatency` por encima de dos segundos; en
ambos casos, la condición debe mantenerse durante cinco minutos. Ajusta estos
umbrales iniciales según el enlace desplegado.

## Comprobaciones útiles

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/buoys
curl http://localhost:8000/api/v1/maintenance/issues
```

Ejecuta las pruebas de la API desde la raíz del repositorio con:

```bash
pytest apps/api/tests
```

## Apagado y reinicio

```bash
docker compose down
```

Para eliminar únicamente el volumen de la base de datos de desarrollo local,
verifica primero el destino y luego ejecuta `docker compose down -v`. Nunca lo
uses en un entorno de producción.
