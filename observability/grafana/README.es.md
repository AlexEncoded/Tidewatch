# Dashboards de Grafana

[English](README.md) | [Español](README.es.md)

Dashboards versionados como JSON para Azure Managed Grafana o una instalación
autogestionada.

El dashboard `tidewatch-overview.json` muestra:

- Número total de lecturas aceptadas.
- Tasa de lecturas aceptadas de todas las familias de sensores, por boya y
  canal redundante.
- Tiempo desde la última lectura ingerida por familia y canal redundante, para
  observar la cadencia real antes de fijar umbrales de alerta.
- Tasa de errores HTTP 5xx de la API.
- Disponibilidad de cada boya durante los últimos cinco minutos.
- Disponibilidad de cada unidad física durante los últimos cinco minutos.
- Temperatura actual por boya.
- Boyas silenciosas.
- Tiempo desde la última lectura.
- Tasa de lecturas por calidad (`good`, `suspect` e `invalid`).
- Nivel de batería por boya.
- Vectores de aceleración y velocidad angular de la IMU por boya, canal y eje.
- Iluminancia ambiental en lux por boya y canal redundante.
- Velocidad y dirección del viento por boya y canal redundante.
- Velocidad y dirección de corrientes marinas por boya y canal redundante.
- Turbidez en NTU por boya y canal redundante.
- Oxígeno disuelto en mg/L por boya y canal redundante.
- pH por boya y canal redundante.
- Conductividad en µS/cm por boya y canal redundante.
- Clorofila-a en µg/L por boya y canal redundante.
- Intensidad de lluvia en mm/h por boya y canal redundante.
- Humedad relativa del aire en porcentaje por boya y canal redundante.
- Temperatura del aire en °C por boya y canal redundante.
- Presión atmosférica en kPa por boya y canal redundante.
- Profundidad del altímetro acústico en metros por boya y canal redundante.
- Estado actual de concordancia de periodo GNSS/IMU por boya.
- Antigüedad de la última ejecución del análisis experimental de oleaje.
- Profundidad de la cola de notificaciones de mantenimiento, trabajo pendiente
  más antiguo, fallos terminales, leases vencidas, reintentos, estado de
  recolección y estados del ciclo de vida.

La configuración de provisioning espera el dashboard en
`/var/lib/grafana/dashboards/tidewatch`. El datasource Prometheus debe estar
configurado con el nombre usado por la instalación de Grafana.
