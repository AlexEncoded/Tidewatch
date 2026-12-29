# Scripts de Azure

[English](README.md) | [Español](README.es.md)

Scripts auxiliares para autenticación, bootstrap, validación y operaciones.

Los scripts deben ser idempotentes y comprobar siempre la suscripción y el
entorno antes de modificar recursos.

Ejemplo de contexto esperado:

```bash
az account show
az aks get-credentials --resource-group <RESOURCE_GROUP> --name <AKS_NAME>
```

## Simulador de telemetría

Con la API local levantada, el simulador crea una boya de prueba y envía cada
10 segundos lecturas A/B de temperatura, presión, salinidad y batería:

```bash
python scripts/telemetry_simulator.py
```

Para enviar un único lote o reutilizar una boya existente:

```bash
python scripts/telemetry_simulator.py --once
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --interval 5
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --device-b-clock-offset-seconds 125
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --once --offline-device B
```

El simulador mantiene cada lote sincronizado internamente y aplica por defecto
un desfase de reloj de 1,5 segundos a la unidad B. Usa la opción para explorar
desfases mayores y validar las métricas y alertas de reloj sin hardware real.
Usa `--offline-device A` o `--offline-device B` para simular una unidad caída y
comprobar que la unidad redundante sigue reportando.

## Ventanas recientes de temperatura desde la API

Con la API en ejecución y una boya enviando telemetría de temperatura, genera
ventanas A/B recientes en formato JSON Lines:

```bash
python scripts/stream_recent_temperature_windows.py \
  --buoy-id TW-XXXXXXXX \
  --output datasets/generated/recent-temperature-windows.jsonl \
  --window-size 24 \
  --sampling-interval-seconds 10 \
  --poll-interval-seconds 5
```

Usa `--once` para consultar una vez y salir. El script ordena los resultados
solapados de la API, conserva un historial acotado por canal y, al reiniciarse,
no vuelve a escribir timestamps de pronóstico ya presentes en el archivo.
Repite `--buoy-id` para incluir varias boyas en el mismo archivo; cada boya y
canal mantiene su propio historial y los IDs deben ser únicos. Un hueco de
cadencia o una lectura `suspect` o `invalid` reinicia el historial de ese canal.
Solicita hasta las 500 lecturas más recientes por canal que permite la API para
recuperar retrasos de sondeo. Las ventanas llevan `data_origin=api` y no se
aceptan en el pipeline de entrenamiento sintético. Al iniciar, se
descarta un último registro JSONL incompleto; un registro completo mal formado
detiene el proceso. La API puede recibir lecturas simuladas, así que este
resultado no demuestra calibración de campo.
Si llegan más de 500 lecturas entre consultas, las más antiguas dejan de estar
disponibles en este endpoint. Los fallos temporales de red y las respuestas
HTTP `408`, `429` o `5xx` se reintentan hasta tres veces. Se respeta una cabecera
`Retry-After` válida, con un máximo de 30 segundos; si falta o no es válida, se
usa backoff exponencial. Las demás respuestas `4xx` fallan inmediatamente.
Mientras se ejecuta, el script mantiene un bloqueo exclusivo sobre su archivo
de salida. Una segunda instancia que use la misma ruta termina con un error. El
archivo lateral `.lock` permanece en disco; el sistema operativo libera el
bloqueo al salir el proceso.

## Evaluación experimental del oleaje

Para comparar el estimador GNSS/IMU con alturas de ola de referencia medidas
independientemente, usa el evaluador offline. Requiere ventanas separadas de
calibración y validación; no modifica la configuración de la API:

```bash
python scripts/evaluate-wave-calibration.py data/labeled-waves.csv
```

El formato CSV y las precauciones para interpretar los resultados están en
[`docs/wave-calibration.md`](../docs/wave-calibration.md).

## Comprobaciones de documentación

Ejecuta localmente la revisión de enlaces Markdown y selectores de idioma con:

```bash
python scripts/check_markdown_docs.py
```
