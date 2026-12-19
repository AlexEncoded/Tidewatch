# Experimento de dirección de olas con GNSS

[English](wave-direction-experiment.md) | [Español](wave-direction-experiment.es.md)

Tidewatch incluye un prototipo offline en
`apps/api/app/domain/wave_direction_experiment.py`. Utiliza muestras
sincronizadas de elevación de la superficie (`eta`) y velocidad GNSS hacia el
este y el norte (`u`, `v`), espectros promediados de Welch y momentos
direccionales de primer orden en los intervalos resolubles de una banda de
frecuencias seleccionada. Informa del rumbo medio de brújula **hacia el que**
viajan las olas en el pico espectral de elevación y de direcciones diagnósticas
por frecuencia; no pretende encontrar el pico de una distribución completa de
dispersión direccional.

El prototipo rechaza cadencias de muestreo irregulares, valores no finitos,
bandas de frecuencia no válidas y registros demasiado cortos para varios
segmentos espectrales. No interpola huecos, no estima un espectro completo de
dispersión direccional ni publica resultados mediante la API. Quien lo invoque
debe filtrar la calidad de los sensores antes de pasarle las muestras. El valor
de concentración mide la longitud del momento direccional de primer orden; el
umbral de 0.1 es una heurística de filtrado, no un límite de calidad calibrado,
y un valor bajo suprime el ángulo. Antes del análisis espectral, elimina la
tendencia lineal de mínimos cuadrados de cada segmento de Welch. Esto reduce la
sensibilidad a derivas lentas, pero no constituye una corrección completa de la
deriva GNSS.

El método subyacente `eta/u/v` obtiene momentos direccionales a partir de
espectros auto y cruzados de la elevación y las velocidades horizontales.
Consulta el método con boyas GNSS de [Lin et al. (2017), apéndice B](https://pmc.ncbi.nlm.nih.gov/articles/PMC5298745/).
La comparación de campo de ese artículo es evidencia para un receptor y una
configuración concretos, no para el hardware de Tidewatch. Los procedimientos
establecidos de NDBC para boyas direccionales también usan movimiento referido
a la Tierra y espectros cruzados, además de mediciones de cabeceo, balanceo y
azimut ([procedimientos de análisis de NDBC](https://www.ndbc.noaa.gov/wavemeas.pdf)).

Las pruebas actuales utilizan ondas planas sintéticas deterministas y un mar
mixto de dos frecuencias para comprobar la conversión a rumbo de brújula, la
selección de la frecuencia pico, la eliminación de tendencias lineales, el
rechazo de energía horizontal ausente y las salvaguardas de cadencia y
frecuencia. Esto solo comprueba el algoritmo. No evalúa la dispersión
direccional cuando varios rumbos comparten frecuencia. Antes de usarlo
operativamente, Tidewatch aún necesita documentación sobre la calidad y
cadencia de la velocidad derivada por Doppler, registros representativos,
comparación con una boya direccional de referencia independiente y pruebas de
mares mixtos, deriva, huecos y dispersión direccional. La API sigue exponiendo
únicamente altura y periodo.

## Evaluación offline mediante CSV

Usa la [plantilla CSV](wave-direction-template.csv) con una fila por muestra
sincronizada. `reference_direction_towards_degrees` debe ser un rumbo de
referencia independiente en grados de brújula, medidos en sentido horario
desde el norte verdadero. Cada `window_id` debe tener un único rumbo de
referencia constante y una sola partición (`calibration` o `validation`); las
ventanas no pueden solaparse en el tiempo. Marca las muestras rechazadas como
`suspect` o `invalid`. El evaluador excluye esas filas y no rellena los huecos
resultantes. Las columnas `hdop` y `satellites` son diagnósticas y opcionales;
elige filtros específicos del receptor con `--maximum-hdop` o
`--minimum-satellites`. Si se solicita un filtro, su columna es obligatoria y
se excluyen las filas con valores ausentes. El informe registra cada recuento
de exclusiones y los límites seleccionados.

Ejecuta el evaluador con una banda de frecuencias explícita, elegida según el
protocolo de muestreo:

```bash
python scripts/evaluate-wave-direction.py data/labeled-directions.csv \
  --minimum-frequency-hz 0.05 --maximum-frequency-hz 0.4 \
  --minimum-window-duration-seconds 512 --segment-length 128 \
  --maximum-hdop 2.0 --minimum-satellites 8
```

El informe JSON registra el SHA-256 de la entrada, los recuentos de calidad, la
cadencia de muestras por ventana, la disponibilidad y los resúmenes de HDOP y
satélites (HDOP mediano y máximo, y número mínimo de satélites), las
estimaciones, los ángulos omitidos y las métricas de error angular circular
para cada partición, incluida la longitud y el número efectivos de segmentos
de Welch. La herramienta calcula el hash del CSV antes y después de cargarlo y
se detiene si cambia durante la lectura, para que la huella registrada
corresponda a los datos evaluados. Cada estimación también incluye los intervalos de frecuencia
resolubles con energía relativa de elevación y, cuando estén disponibles, la
dirección y concentración del momento de primer orden. Son datos diagnósticos:
no reconstruyen una distribución direccional.

Los resúmenes de metadatos describen las muestras aceptadas con calidad
`good`, incluidas las aceptadas cuando no se configuró ningún umbral GNSS. Las
particiones de calibración y validación solo se incluyen en el informe; no se
seleccionan ni ajustan parámetros. La herramienta requiere una cadencia
uniforme para las muestras `good` y varios segmentos de Welch solapados. La
duración mínima de ventana es obligatoria y debe elegirse para el receptor, el
protocolo del estado de mar y el instrumento de referencia; el valor del
ejemplo es ilustrativo, no un umbral científico universal.

El error medio firmado se calcula de forma circular y se omite si su dirección
no está definida porque los errores se cancelan en el círculo. Los umbrales de
HDOP y de número de satélites deben justificarse para el receptor y el
despliegue; los valores del ejemplo son ilustrativos, no estándares de calidad.
Los valores sintéticos pueden comprobar el comportamiento del código, pero no
deben tratarse como evidencia de calibración ni de validación de campo.

## Lista de verificación para la validación de campo

Esta lista sirve para planificar una campaña; no es un estándar de adquisición
validado. Estudios con boyas GNSS han comparado mediciones con instrumentación
independiente para olas, mientras que los procedimientos operativos para boyas
direccionales también controlan la calidad del movimiento y del rumbo ([estudio
de campo con boya GPS](https://doi.org/10.1175/JTECH-D-11-00128.1),
[procedimientos de análisis de NDBC](https://www.ndbc.noaa.gov/wavemeas.pdf)).
Esos resultados no establecen límites de aceptación para el hardware de
Tidewatch.

Antes de recopilar un conjunto de datos de validación, registra:

1. **Configuración del instrumento:** modelo de la boya y del receptor,
   ubicación de la antena, firmware, modo de procesamiento GNSS, modelo y
   calibración de la IMU, sistema de coordenadas, desplazamientos de los
   sensores e indica si la velocidad horizontal se deriva por Doppler o se
   calcula a partir de posiciones. Conserva los archivos nativos del receptor
   y de la IMU.
2. **Tiempo y muestreo:** fuente del reloj UTC, desfase medido entre los flujos,
   frecuencias de muestreo, cadencia observada, indicadores de muestras
   descartadas y procedimiento para sincronizar los registros GNSS, IMU y de
   referencia. No ocultes huecos mediante interpolación para este evaluador.
3. **Referencia independiente:** utiliza un instrumento direccional de olas
   con convención de rumbo y marcas de calidad documentadas. Registra su
   ubicación, distancia respecto a la boya de prueba, profundidad del agua y
   alineación temporal; informa de estos datos porque afectan a la
   representatividad de la comparación.
4. **Análisis predefinido:** elige la banda de frecuencias, la duración mínima
   de ventana, la longitud del segmento de Welch, los límites de calidad GNSS
   y el error angular circular aceptable antes de evaluar las ventanas
   reservadas. Estos valores deben proceder del receptor y del protocolo de la
   campaña; este documento no establece valores universales.
5. **Ventanas separadas:** asigna ventanas temporales completas y no solapadas
   a calibración o validación antes de examinar sus errores. Conserva los
   registros originales, etiquetas, decisiones de calidad, comando del
   evaluador y hash del informe para permitir la reproducibilidad.
6. **Revisión por condiciones:** informa del error circular, estimaciones
   omitidas, cobertura de muestras y calidad del instrumento y de la referencia
   según el estado de mar y el despliegue. Una buena puntuación agregada no debe
   ocultar condiciones en las que la estimación no sea fiable.

Considera el resultado exploratorio hasta que se revisen la referencia elegida,
la configuración del hardware y los criterios de aceptación para el despliegue
previsto.
