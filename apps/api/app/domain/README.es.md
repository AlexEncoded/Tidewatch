# Capa de dominio

[English](README.md) | [Español](README.es.md)

El paquete de dominio contiene reglas de negocio de Tidewatch que no requieren
base de datos, framework HTTP, cliente de métricas ni entidades de
persistencia. Sus servicios operan con valores simples o entradas pequeñas de
dominio y devuelven estimaciones o decisiones inmutables.
Los contextos de negocio son independientes entre sí; los contratos y tipos
primitivos compartidos viven en `shared/`. Una prueba arquitectónica protege
este límite.

Las reglas actuales incluyen:

- decisiones y completitud de canales de sensores redundantes;
- los resúmenes de flota y las decisiones de salud persistidas prefieren el
  canal con mejor calidad de lectura y conservan A como desempate;
- la evaluación de canales ausentes admite claves A/B omitidas y rechaza
  canales físicos desconocidos;
- cálculos de variación de salud de sensores, umbrales y estado agregado. El
  mapa `SENSOR_DEGRADATION_THRESHOLDS` define explícitamente el margen para cada
  variación de dominio; las variaciones deben ser finitas, no negativas y usar
  un nombre de sensor registrado;
- antigüedad de heartbeat de dispositivos y resúmenes de salud operativa;
- pertenencia del dispositivo físico y coherencia del canal de telemetría;
- salud de baterías redundantes con umbrales finitos y no negativos y
  porcentajes acotados; las instantáneas de salud son inmutables y validan
  conjuntamente el estado, la variación y el dispositivo con menor carga;
- los límites del porcentaje de batería y la validación de valores finitos
  pertenecen a `battery.py`;
- las instantáneas de telemetría de batería validan el canal propietario A/B,
  la identidad física opcional del dispositivo y el porcentaje de batería en
  el módulo de dominio de batería;
- las instantáneas de posición GNSS validan las coordenadas y los metadatos de
  fijación en el módulo de dominio de ubicación de flota;
- las muestras IMU validan la aceleración y la velocidad angular en su módulo
  de dominio específico, compartiendo las invariantes de canal y calidad;
- las muestras de luz ambiental aplican el rango de lux en su módulo de sensor;
- las muestras de viento aplican límites de velocidad y dirección en su módulo
  de sensor;
- las muestras de corriente marina aplican límites de velocidad y dirección en
  su módulo de sensor;
- las muestras de salinidad aplican límites PSU en su módulo de sensor;
- las muestras de turbidez aplican límites NTU en su módulo de sensor;
- las muestras de oxígeno disuelto aplican límites de mg/L en su módulo de
  sensor;
- las muestras de pH aplican el rango de dominio en su módulo de sensor;
- las muestras de conductividad aplican límites de µS/cm en su módulo de sensor;
- las muestras de clorofila-a aplican límites de µg/L en su módulo de sensor;
- las muestras de lluvia aplican límites de mm/h en su módulo de sensor;
- las muestras de humedad aplican límites porcentuales en su módulo de sensor;
- las muestras de temperatura del aire aplican límites Celsius en su módulo de
  sensor;
- las muestras de presión atmosférica aplican límites de kPa en su módulo de
  sensor;
- las muestras de altímetro acústico aplican límites de profundidad en su
  módulo de sensor;
- las muestras acústicas subacuáticas aplican límites de intensidad de eco en
  su módulo de sensor;
- las invariantes compartidas de canal A/B, calidad, ID de dispositivo, ID de
  sensor y firmware residen en `sensor_telemetry.py`;
- la estimación histórica de descarga de batería ordena las muestras por hora
  de medición y rechaza porcentajes fuera del rango físico;
- la selección de telemetría utilizable y la clasificación de calidad de
  lectura conviven en `reading_quality.py`;
- cálculo puro de tiempos y límites de reintento en `shared/retry.py`;
  telemetría conserva un alias compatible en `telemetry/job_retry.py`;
- clasificación de incidencias de mantenimiento a partir de instantáneas de
  boyas, sensores y dispositivos;
- clasificación de silencio y deriva de boyas con umbrales finitos y positivos
  y entradas de velocidad físicamente válidas;
- diferencias escalares, vectoriales y circulares de dirección;
- estimaciones de movimiento, presión, temperatura, batería y olas; los
  análisis de temperatura excluyen lecturas de calidad no válida y aplican el
  rango físico;
- un prototipo offline de olas direccionales GNSS `eta/u/v` que evalúa la
  dirección media en la frecuencia pico de elevación sin conectarse a una ruta
  de la API;
- la clasificación de anomalías de temperatura crea instantáneas de alerta
  únicamente a partir de resultados anómalos completos;
- la sincronización GNSS/IMU filtra por calidad y limita las estimaciones
  fusionadas a la ventana temporal compartida; después, el servicio de dominio
  ensambla la instantánea final de olas.

Los adaptadores de la capa de aplicación convierten estos resultados en
modelos de respuesta de la API. El código de dominio debe seguir siendo
determinista y comprobable de forma independiente.

Los elementos primitivos compartidos entre contextos se agrupan en `shared/`:
tipos de confianza del análisis y estado de mar, diferencias
escalares/vectoriales/circulares y reglas temporales compartidas.
