# Simulador de boyas Tidewatch

[English](README.md) | [Español](README.es.md)

Simulador de una boya que envía periódicamente lecturas A/B sincronizadas para
las 18 familias: temperatura, presión, salinidad, IMU, luz ambiental, viento,
corriente marina, turbidez, oxígeno disuelto, pH, conductividad, clorofila-a,
lluvia, humedad, temperatura del aire, presión atmosférica, altímetro acústico
y acústica submarina. Cada lote incluye también batería A/B y ubicación GNSS.
Es una fuente reproducible para desarrollo local y pruebas de extremo a
extremo; sus valores son sintéticos y no sirven para calibrar sensores.

## Configuración

| Variable | Por defecto | Descripción |
|---|---|---|
| `API_URL` | `http://localhost:8000` | URL de la API |
| `BUOY_NAME` | `Mediterranean Sentinel` | Nombre de la boya simulada |
| `INTERVAL_SECONDS` | `10` | Frecuencia; debe ser un valor finito mayor que cero |
| `BASE_TEMPERATURE_CELSIUS` | `19.5` | Temperatura inicial |
| `BASE_PRESSURE_KPA` | `101.3` | Presión marina inicial |
| `BASE_SALINITY_PSU` | `35.2` | Salinidad inicial |
| `BASE_AMBIENT_LIGHT_LUX` | `1200` | Luz ambiental inicial |
| `BASE_WIND_SPEED_MPS` | `4` | Velocidad inicial del viento |
| `BASE_WIND_DIRECTION_DEGREES` | `180` | Dirección inicial del viento |
| `BASE_CURRENT_SPEED_MPS` | `0.8` | Velocidad inicial de la corriente marina |
| `BASE_CURRENT_DIRECTION_DEGREES` | `90` | Dirección inicial de la corriente marina |
| `BASE_TURBIDITY_NTU` | `3` | Turbidez inicial |
| `BASE_DISSOLVED_OXYGEN_MG_L` | `7.5` | Oxígeno disuelto inicial |
| `BASE_PH` | `8.1` | pH inicial |
| `BASE_CONDUCTIVITY_US_CM` | `51000` | Conductividad inicial |
| `BASE_CHLOROPHYLL_A_UG_L` | `4.2` | Clorofila-a inicial |
| `BASE_RAINFALL_MM_H` | `0` | Intensidad inicial de lluvia |
| `BASE_HUMIDITY_PERCENT` | `75` | Humedad relativa inicial |
| `BASE_AIR_TEMPERATURE_CELSIUS` | `24` | Temperatura inicial del aire |
| `BASE_ATMOSPHERIC_PRESSURE_KPA` | `101.3` | Presión atmosférica inicial |
| `BASE_ACOUSTIC_ALTIMETER_DEPTH_METERS` | `12` | Profundidad acústica inicial |
| `BASE_UNDERWATER_ACOUSTIC_ECHO_INTENSITY_DB` | `-42` | Intensidad inicial del eco submarino |
| `BASE_BATTERY_PERCENT` | `100` | Batería inicial de cada unidad |
| `BASE_LATITUDE` | `36.7` | Latitud inicial |
| `BASE_LONGITUDE` | `3.1` | Longitud inicial |
| `TELEMETRY_RETRIES` | `3` | Número entero no negativo de reintentos ante red o errores `5xx` |
| `RETRY_BACKOFF_SECONDS` | `1` | Espera inicial finita y no negativa; el backoff exponencial se limita a 60 segundos |
| `SENSOR_FIRMWARE_VERSION` | `2.4.1` | Versión emitida para los sensores simulados |

El simulador crea la boya automáticamente si todavía no existe.
Los errores de validación `4xx` no se reintentan; los errores temporales de red
o del servidor usan backoff exponencial.
La posición se desplaza ligeramente en cada ciclo para simular movimiento.
Las lecturas usan timestamps sincronizados, `sensor_id` estable por familia y
canal, y la versión de firmware configurada.
El simulador no espera después del último intento fallido.

Los tests del worker se ejecutan con `pytest` en GitHub Actions.
