# Evaluación offline del estimador de olas

[English](wave-calibration.md) | [Español](wave-calibration.es.md)

La estimación de altura de ola con GNSS/IMU es experimental y su factor IMU
predeterminado no constituye una calibración de campo. Esta herramienta evalúa
factores candidatos frente a una referencia independiente de altura de ola; no
actualiza la configuración de la API ni modifica el comportamiento en
producción.

La estimación en vivo combina muestras GNSS e IMU únicamente dentro del
intervalo temporal cubierto por ambas fuentes. Si sus ventanas no se solapan,
la API informa de datos insuficientes en vez de combinar rangos de sensores no
relacionados.

Para el periodo experimental, cada sensor se analiza de forma independiente
mediante cruces ascendentes interpolados de su media sin tendencia. Las marcas
de tiempo duplicadas se consolidan. Las interrupciones largas dividen las
muestras en segmentos separados: la cadencia nominal se estima a partir de la
mitad más corta de los intervalos observados, y un intervalo superior a tres
veces esa cadencia inicia un segmento nuevo. Así, las interrupciones no se
confunden con el muestreo normal cuando la mayoría de los intervalos son
largos. Los periodos de GNSS e IMU solo se promedian si ambos están disponibles
y difieren como máximo un 25 % respecto a la estimación menor. Si la diferencia
es mayor, se omite el periodo fusionado y se informa `sensor_disagreement`; una
fuente utilizable todavía puede proporcionar una estimación parcial. La
confianza del periodo y de la altura sigue siendo experimental hasta que se
valide con mediciones de campo independientes.

Prepara un CSV con una fila por muestra de sensor sincronizada y estas
columnas. Empieza con la [plantilla CSV](wave-calibration-template.csv) vacía;
solo contiene encabezados para evitar que ejemplos o mediciones simuladas se
confundan con evidencia de calibración.

| Columna | Significado |
|---|---|
| `window_id` | Identificador compartido por las muestras de una ventana de evaluación |
| `split` | `calibration` o `validation`; no uses ventanas de validación para ajustar parámetros |
| `measured_at` | Hora de la muestra en ISO 8601, con desplazamiento UTC explícito o `Z` |
| `gnss_altitude_m` | Altitud GNSS en metros |
| `imu_vertical_acceleration_mps2` | Aceleración vertical en m/s² |
| `reference_wave_height_m` | Altura de ola medida de forma independiente para la ventana, en metros |
| `reference_uncertainty_m` (opcional) | Incertidumbre absoluta positiva del instrumento de referencia, en metros; constante en toda la ventana |
| `quality` (opcional) | `good`, `suspect` o `invalid`; solo se evalúan las muestras `good` |

El valor de referencia debe ser constante dentro de cada ventana. Cada ventana
necesita al menos dos muestras GNSS y dos IMU dentro del rango temporal común a
ambas modalidades. Se permiten celdas vacías de sensor si las demás muestras de
la ventana cumplen ese mínimo, pero una fila `good` no puede tener vacías ambas
celdas de sensor. El evaluador excluye las muestras fuera del intervalo común
GNSS/IMU e informa de la cobertura del intervalo conservado. Las marcas de
tiempo deben incluir zona horaria. Una marca puede aparecer dos veces dentro
de una ventana si una fila contiene GNSS y otra IMU; se rechazan las marcas
duplicadas para la misma modalidad y las marcas reutilizadas en otra ventana.
Los rangos temporales de dos ventanas no pueden solaparse, aunque sus marcas de
muestra sean distintas. Así se evita reutilizar un mismo evento de ola como
varias observaciones y se previene la fuga temporal entre calibración y
validación. Cuando sea posible, incluye los valores GNSS e IMU simultáneos en
una misma fila; también se aceptan filas separadas para cada modalidad.
Utiliza una fuente de referencia documentada y medida de forma independiente;
no uses resultados del simulador como evidencia de calibración. Si se omite la
columna opcional `quality`, todas las filas se consideran `good` por
compatibilidad; el informe JSON indica si había filtrado por calidad y cuántas
filas se excluyeron. Estos recuentos se refieren a filas CSV: una fila con
valores GNSS e IMU cuenta una vez, mientras que cada valor de sensor cuenta por
separado en el informe de cobertura por ventana.

Ejecuta el evaluador desde la raíz del repositorio:

```bash
python scripts/evaluate-wave-calibration.py data/labeled-waves.csv
```

Selecciona el factor con menor RMSE en las ventanas `calibration` y después
informa MAE, RMSE y sesgo firmado para los factores de referencia y seleccionado
en las divisiones `calibration` y `validation` intacta. Si hay empate en RMSE,
gana de forma determinista el factor menor. Comparar los errores de
calibración y validación ayuda a detectar sobreajuste. El informe JSON también
enumera, para cada ventana, las estimaciones de altura de referencia y
seleccionada con el error firmado frente a su referencia, junto con los
recuentos de muestras por sensor, la duración transcurrida y los intervalos
mediano y máximo entre muestras conservadas para cada sensor. Los errores por
ventana ayudan a encontrar valores atípicos que las métricas agregadas pueden
ocultar; los datos de cadencia ayudan a identificar muestreos irregulares e
interrupciones largas. Como el estimador usa un rango para cada ventana, compara
solo ventanas con duraciones adecuadas para el mismo protocolo de medición;
investiga diferencias grandes de duración antes de interpretar las métricas de
error. El informe incluye el SHA-256 del archivo de entrada y los límites y el
paso de búsqueda del factor para poder rastrear los datos y ajustes exactos. La
herramienta calcula el hash antes y después de leer el CSV y se detiene si el
archivo cambia durante la lectura, para que la huella registrada corresponda a
los datos evaluados. La búsqueda predeterminada abarca de 0 a 10 en incrementos
de 0.01; la búsqueda admite como máximo 100.001 candidatos y rechaza pasos que
superen ese límite antes de evaluar los datos. Si se incluye la incertidumbre
de referencia, también se informan los errores por ventana
como múltiplos de esa incertidumbre indicada. Estas proporciones son
descriptivas: no cambian la selección del factor ni representan confianza
estadística.

Para cambiar la resolución de búsqueda o el valor de referencia:

```bash
python scripts/evaluate-wave-calibration.py data/labeled-waves.csv \
  --baseline-factor 0.1 --max-factor 5 --step 0.005
```

Conserva junto a cada informe de evaluación los datos de origen, el método de
sincronización de sensores, la definición de las ventanas y la incertidumbre
del instrumento de referencia. Un error de validación menor solo aporta
evidencia para ese conjunto de datos y esa configuración; antes de considerar
un factor específico para una boya sigue siendo necesaria una revisión del
dominio.
