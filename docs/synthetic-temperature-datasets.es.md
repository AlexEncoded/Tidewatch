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

La generación escribe las filas en flujo a un CSV temporal y sustituye el
destino de forma atómica al terminar. Así el uso de memoria no crece con el
número de muestras y una configuración inválida no destruye un dataset anterior.

## Ejecutar el experimento local completo

Genera el CSV, lo procesa en flujo para construir ventanas, ajusta el modelo
CPU y escribe el informe con un solo comando:

```bash
python scripts/run_synthetic_temperature_experiment.py \
  --output-dir datasets/generated/temperature-experiment \
  --seed 42 \
  --buoys 3 \
  --samples 672 \
  --interval-seconds 900 \
  --window-size 24 \
  --horizon 1
```

El directorio contiene el CSV sintético, las ventanas JSON Lines, el informe
JSON y `temperature-manifest.json`. Repetir el comando con las mismas opciones
reproduce los cuatro archivos.
El informe guarda el SHA-256 del CSV original además de la huella de las
ventanas; el ID integral del experimento incluye ambos artefactos y el modelo.
El hash se calcula por bloques acotados y se vuelve a comprobar alrededor de la
generación de ventanas para detectar cambios concurrentes.
El pipeline prepara los cuatro archivos en un directorio temporal y solo los
publica cuando terminan correctamente la generación y la evaluación. Verifica
el manifiesto temporal antes de publicar y conserva el conjunto anterior si
falla la validación, una fase o un reemplazo durante la publicación.
El informe guarda también la configuración completa de generación y ventanas,
con la hora inicial normalizada a UTC; el ID incluye esos parámetros.
El manifiesto enumera el dataset, las ventanas, el informe y la huella del
modelo con sus formatos y hashes SHA-256, para verificar los artefactos copiados
frente a un mismo ID reproducible de experimento.

Verifica el experimento copiado antes de usarlo:

```bash
python scripts/verify_synthetic_temperature_manifest.py \
  --manifest datasets/generated/temperature-experiment/temperature-manifest.json
```

El verificador comprueba los hashes de los archivos, recalcula el ID del
experimento a partir del dataset, la configuración, las ventanas y el modelo,
confirma la huella del modelo, comprueba que la cadencia, el tamaño de ventana
y el horizonte configurados coincidan con el artefacto, y rechaza rutas que
salgan del directorio del manifiesto, incluido el propio archivo de manifiesto.

Lista los experimentos verificados de un archivo local:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated
```

El catálogo emite JSON estable con rutas de manifiestos, IDs de experimento y
la configuración completa del experimento, además de formatos, versiones de
esquema y hashes SHA-256 del dataset, las ventanas, el informe de evaluación y
el modelo. La versión 3 del esquema identifica este formato del catálogo. Si un
manifiesto no es válido, detiene el catálogo e
indica su ruta relativa. Para guardar una instantánea reutilizable, usa
`--output`; se escribe en un archivo temporal y sustituye el destino de forma
atómica cuando termina la serialización:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --output datasets/generated/temperature-catalog.json
```

Comprueba después que la instantánea aún coincide con los bundles de
experimentos verificados:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --verify-output datasets/generated/temperature-catalog.json
```

Registra los bundles de experimentos verificados en un índice SQLite local:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --database datasets/generated/temperature-registry.sqlite
```

El registro conserva los IDs de experimento, la configuración, las huellas de
los manifiestos y el formato, la versión, la ruta y el SHA-256 de cada dataset,
ventana, informe y artefacto de modelo. Volver a registrar el mismo bundle no
produce cambios. Rechaza un manifiesto que reutilice un ID existente con
contenido distinto y revierte toda la operación si hay un conflicto. Guarda
este SQLite en `datasets/generated/`, que Git ignora; es un índice local, no el
futuro servicio de registro compartido.

Consulta la instantánea registrada como JSON estable, sin volver a recorrer el
archivo de experimentos:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --list \
  --database datasets/generated/temperature-registry.sqlite
```

Verifica cada manifiesto y artefacto registrado contra el archivo local y los
hashes guardados en SQLite:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --verify \
  --database datasets/generated/temperature-registry.sqlite
```

La verificación falla si falta un archivo, cambió o ya no coincide con su ID
de experimento o con los metadatos del registro. También compara los IDs del
archivo y del registro; falla si hay un experimento aún no registrado o una
entrada obsoleta en el registro.

Los informes de evaluación incluyen `experiment_report_schema_version` para
distinguir cambios de formato de las versiones del modelo y las ventanas.

## Crear ventanas de predicción

Construye ventanas deslizantes sin mezclar boyas ni canales de sensor:

```bash
python scripts/build_synthetic_temperature_windows.py \
  --input datasets/generated/temperature.csv \
  --output datasets/generated/temperature-windows.jsonl \
  --window-size 24 \
  --horizon 1
```

La partición se asigna según la fila objetivo. Las ventanas de validación pueden
usar observaciones anteriores de entrenamiento como historial, pero todas las
marcas temporales de entrada preceden al objetivo. El CSV se consume en flujo,
con historial acotado por boya/canal, sin cargar el dataset completo en memoria.
Las marcas temporales deben llegar en orden creciente dentro de cada serie. La
salida JSON Lines conserva la marca sintética y solo reemplaza un archivo previo
si la generación termina correctamente. La versión 2 del dataset registra
`sampling_interval_seconds`; una muestra ausente o irregular reinicia el
historial de esa serie para impedir ventanas que crucen el hueco. La versión 2
del esquema de ventanas guarda el intervalo, el tamaño y el horizonte, medidos
en número de muestras. El constructor informa filas, series, huecos de cadencia
y ventanas emitidas; el informe integral conserva esos conteos en
`window_generation`.

## Ajustar y evaluar un modelo sencillo en CPU

El evaluador ajusta una regresión lineal de un retardo usando solo los objetivos
train. La compara con persistencia (el último valor de entrada) y la media de la
ventana; informa MAE y RMSE por separado para train y validation:

```bash
python scripts/evaluate_synthetic_temperature_baselines.py \
  --input datasets/generated/temperature-windows.jsonl \
  --output datasets/generated/temperature-baselines.json
```

Es un experimento pequeño con datos sintéticos, no un pronóstico operativo. El
informe registra coeficientes y cantidad de muestras train, además de la versión
y semilla del dataset sintético.

La versión 2 del informe incluye `model_artifact.sha256`, la huella del JSON
canónico con la definición y los coeficientes ajustados. Los informes de
evaluación independientes e integrales identifican el modelo por separado del
dataset y reproducen la huella cuando el entrenamiento da la misma salida.

Cada ventana incluye versión de esquema, tamaño y horizonte. El informe calcula
el SHA-256 exacto del JSON Lines y deriva un ID estable del experimento a partir
de esa huella y la definición del modelo ajustado. Repetir la ejecución sobre el
mismo archivo produce el mismo informe; esto da trazabilidad local, no un
registro de modelos.

Las métricas también se agrupan por la etiqueta de anomalía sintética del
objetivo, por separado en train y validation. Esto permite ver cómo afectan los
picos inyectados al error; la etiqueta solo se usa para informar, nunca como
entrada del modelo.
El informe resume validation indicando los predictores con menor MAE y RMSE, y
la mejora de MAE del modelo lineal frente a persistencia (1 equivale a error
cero; un valor negativo indica peor MAE que persistencia). Los empates siguen el
orden fijo de predictores y la mejora queda vacía si persistencia tiene MAE cero.
La selección se basa solo en métricas de validation.

La evaluación recorre el JSON Lines dos veces con estadísticas de ajuste en
flujo y acumuladores de métricas de tamaño constante, sin cargar todas las
ventanas en memoria. Comprueba la huella antes y después y rechaza el archivo si
cambia durante el cálculo. También comprueba que las entradas abarquen exactamente
`window_size - 1` intervalos y que el objetivo quede a `horizon` intervalos de la
última entrada; rechaza ventanas mal formadas o con fuga temporal.
