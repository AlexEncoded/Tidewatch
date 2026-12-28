# Interfaz web de Tidewatch

[English](README.md) | [Español](README.es.md)

Dashboard operativo para consultar la flota de boyas, sus condiciones
ambientales, estado, batería redundante, movimiento y última comunicación.
Cada tarjeta muestra también el estado, canal y antigüedad del heartbeat de sus
unidades físicas A/B, además de la última lectura de cada canal de sensor
redundante A/B.
El catálogo visual cubre las 18 familias de sensores y la batería; viento y
corriente muestran velocidad y dirección.
El estado de salud también identifica los canales que faltan y las familias
degradadas. Cada sensor redundante muestra la decisión del API: promediar,
usar A o B como alternativa, o marcar el par como inválido.
Cada lectura muestra su propia calidad `good`, `suspect` o `invalid` cuando el
contrato del sensor la proporciona, además de su antigüedad calculada desde
`measured_at`. Las fechas ausentes o inválidas se muestran como desconocidas y
las fechas futuras se marcan como relojes adelantados.
La antigüedad avanza en el navegador cada segundo sin enviar peticiones
adicionales a la API.

## Ejecutar con Docker Compose

```bash
docker compose up --build
```

Abrir <http://localhost:8080>.

Nginx hace proxy de `/api/` hacia el servicio interno de la API. El dashboard
se actualiza automáticamente cada 15 segundos.

Cada tarjeta muestra también el resumen acumulado de calidad de datos de la
boya: lecturas `good`, `suspect` e `invalid`. Las lecturas inválidas siguen
siendo visibles en el histórico, pero no participan en los análisis. También
muestra la velocidad media y distancia recorrida cuando existen posiciones
suficientes para calcular el movimiento. El mapa dibuja además la trayectoria
reciente de cada boya a partir de su histórico de posiciones.
El botón `Export positions` descarga el snapshot CSV de posiciones de toda la
flota para análisis offline. La tarjeta también compara el nivel de batería de
las unidades físicas A/B y señala divergencias.
También muestra la autonomía estimada de cada unidad cuando existe suficiente
histórico de batería.
