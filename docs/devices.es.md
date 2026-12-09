# Dispositivos físicos de las boyas

[English](devices.md) | [Español](devices.es.md)

Cada boya puede registrar una unidad física para el canal `A` y otra para el
canal `B`. Aplica la migración de base de datos `0046_devices` antes de usar el
registro.

Registra una unidad con `POST /api/v1/buoys/{buoy_id}/devices`:

```json
{
  "device_id": "buoy-01-unit-a",
  "sensor_channel": "A",
  "firmware_version": "3.0.0"
}
```

La respuesta es `201` e incluye el ID de la boya, la fecha y hora del registro y
el estado inicial `active`. La versión del firmware es opcional. Los IDs de
dispositivo son únicos globalmente; los canales son únicos dentro de cada boya.
Los IDs duplicados o los canales ocupados devuelven `409`, incluidos los
conflictos que se produzcan entre la validación y la inserción.

`GET /api/v1/buoys/{buoy_id}/devices` enumera las unidades registradas en orden
de canal. Si la boya existe y no tiene dispositivos registrados, devuelve una
lista vacía.

`GET /api/v1/buoys/{buoy_id}/devices/health` devuelve el resumen operativo de
cada unidad registrada: estado administrativo, último heartbeat, antigüedad en
segundos y `is_stale`. Las unidades activas sin heartbeat, o cuyo heartbeat
supera el parámetro de consulta `max_age_minutes` (30 por defecto), se marcan
como obsoletas. La antigüedad de la telemetría por sí sola no marca como
obsoletas las unidades en estado `maintenance` o `inactive`.

Los lotes de telemetría pueden incluir el campo opcional `device_id`. Si está
presente, la API comprueba que la unidad pertenezca a la boya y registra la hora
de su comunicación más reciente. Un dispositivo de otra boya o desconocido
devuelve `404`. Se siguen admitiendo los lotes sin `device_id` para remitentes
heredados.

Usa `PATCH /api/v1/buoys/{buoy_id}/devices/{device_id}/status` con
`{"status": "maintenance"}` para actualizar una unidad. Los estados permitidos
son `active`, `maintenance` e `inactive`. Los estados no válidos devuelven
`422`; las boyas desconocidas, los dispositivos desconocidos y los dispositivos
pertenecientes a otra boya devuelven `404`.

Actualmente, el registro almacena la identidad y el estado administrativo.
Cambiar el estado de un dispositivo no cambia el estado de la boya ni filtra la
telemetría. Los lotes de posiciones GNSS, lecturas IMU y todas las familias de
sensores actuales conservan el `device_id` del lote de origen cuando se
proporciona. Las lecturas de batería siguen usando como clave de dispositivo su
identificador redundante de canal (`A` o `B`). Las lecturas de ubicación GNSS
pueden incluir las componentes instantáneas de velocidad este, norte y arriba
del receptor, en metros por segundo. Estos valores opcionales se conservan en
el historial de ubicaciones y se exponen como métricas de velocidad GNSS; los
remitentes heredados pueden seguir omitiéndolos.

Las unidades activas que se marcan como obsoletas según la misma regla de
heartbeat generan una incidencia de mantenimiento `stale_device`, de modo que
la cola operativa y el endpoint de salud de dispositivos muestran la misma
condición.
