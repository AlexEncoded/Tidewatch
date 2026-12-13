# Datasets sintéticos de temperatura

[English](synthetic-temperature-datasets.md) | [Español](synthetic-temperature-datasets.es.md)

Genera un CSV determinista para experimentar localmente con el pipeline de
predicción:

```bash
python scripts/generate_synthetic_temperature_dataset.py \
  --output datasets/generated/temperature.csv \
  --seed 42 \
  --buoys 3 \
  --samples 672 \
  --interval-seconds 900 \
  --start 2026-01-01T00:00:00Z
```

El archivo contiene dos lecturas A/B correlacionadas por boya e instante, un
ciclo diario suave, una deriva pequeña, ruido de medición y picos de temperatura
etiquetados. La separación temporal es cronológica: el primer 80 % de cada
serie va a `train` y el resto a `validation`, evitando usar observaciones
futuras durante el entrenamiento.

Cada fila indica `data_origin=synthetic` e incluye la versión y semilla del
dataset. Git ignora los archivos generados dentro de `datasets/generated/`.
Estos valores solo sirven para probar herramientas de datos; no son mediciones
de campo, evidencia de calibración ni predicciones utilizadas por Tidewatch.
