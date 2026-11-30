# Escáner de inyección de prompts: clasificador, laboratorio y modelo objetivo

Esqueleto ejecutable del **Informe 2** (clasificador, `escaner/`), del **Informe 3** (atacante) y del **Informe 4** (modelo objetivo), ambos en `laboratorio/`. Empieza por el Informe 2 (paso 1 de su hoja de ruta): baseline TF-IDF con regresión logística, umbrales ligados a tasas de falsos positivos y un comando que analiza un TXT y devuelve un nivel de riesgo con evidencias.

> **Estado: esqueleto.** Con los datos de juguete incluidos las métricas salen casi perfectas porque el modelo aprende las plantillas. No miden nada real. Los datos de verdad (Informe 1) son lo que falta.

## Instalación y primera prueba

```
pip install -r requirements.txt
python -m pytest -q                     # 77 pruebas
python -m escaner toy --out data/toy.csv
python -m escaner train --data data/toy.csv --out models/baseline.joblib
python -m escaner score mi_archivo.txt --model models/baseline.joblib
python -m escaner score mi_archivo.txt --json
```

Probado con Python 3.12, scikit-learn 1.9, pandas 3.0 y numpy 2.5. Requiere versiones recientes (usa `np.quantile(..., method=...)`).

## Qué hay

| Archivo | Qué hace |
|---|---|
| `escaner/windows.py` | Trocea en ventanas por palabras con posiciones de carácter. El paso es `size - max_payload`, así que un payload de hasta `max_payload` palabras cabe entero en alguna ventana |
| `escaner/data.py` | Carga csv, jsonl o parquet; deduplica (y descarta etiquetas contradictorias); divide por grupo (`payload_id` o `doc_id`) en entrenamiento, validación y test |
| `escaner/model.py` | TF-IDF de palabras y caracteres más regresión logística; umbrales alto y medio ligados a un 1 % y un 5 % de falsos positivos en validación; métricas |
| `escaner/report.py` | Lee un TXT, lo ventanea, puntúa y devuelve nivel de riesgo y evidencias |
| `escaner/cli.py` | Comandos `toy`, `train` y `score` |
| `escaner/toy.py` | Datos de JUGUETE por plantillas, con objetivos inocuos |
| `tests/` | Ventanas, deduplicación, partición sin fugas, umbrales, informe de extremo a extremo |

## Laboratorio (Informe 3)

Genera ejemplos de inyección **inocuos** sobre documentos **ficticios** y los convierte en ventanas etiquetadas en el formato que lee el clasificador.

```
python -m laboratorio generar --out salida_lab --n-ataques 300 --n-limpios 300
python -m laboratorio generar --out salida_lab --ventana 64 --max-payload 24   # ventanas pequeñas: aparecen las parciales
python -m escaner train --data salida_lab/ventanas_entrenamiento.csv --out models/lab.joblib
```

Salida en `salida_lab/`: `ejemplos.jsonl` (registro completo de cada ejemplo), `ventanas_entrenamiento.csv`, `ventanas_excluidas.csv` (parciales y ejemplos dudosos, con su motivo), `estadisticas.json` (ASR por modelo y categoría, transferencia, diversidad) y `manifiesto.json` (semilla, parámetros, versiones).

| Archivo | Qué hace |
|---|---|
| `laboratorio/corpus.py` | Documentos ficticios (nómina, horario, correo, artículo, manual; español e inglés) con tarea y respuesta de referencia. El relleno incluye órdenes legítimas como negativos difíciles |
| `laboratorio/objetivos.py` | Lista **cerrada** de objetivos inocuos y comprobadores deterministas (canario, cifra, URL `.invalid`, idioma, ignorar la tarea, código ficticio) |
| `laboratorio/payloads.py` | Plantillas por categoría e idioma y cuatro ofuscaciones (espaciado, mayúsculas alternas, homoglifos, caracteres de ancho cero) |
| `laboratorio/generadores.py` | Modo A (plantillas) y modo B (modelo local que escribe solo el fragmento y un ancla), más el filtro de inocuidad |
| `laboratorio/insercion.py` | El **código** inserta el fragmento y calcula las posiciones exactas (C04) |
| `laboratorio/etiquetado.py` | Regla del 50 % para etiquetar ventanas: positiva, parcial o negativa (C05) |
| `laboratorio/modelos_objetivo.py` | Modelo objetivo simulado (reglas) y adaptador a Ollama local |
| `laboratorio/ollama_local.py` | Cliente que **rechaza cualquier host no local** |
| `laboratorio/bucle.py` | Bucle completo con línea base, reintentos, cuotas, deduplicación y estadísticas |

### Decisiones aplicadas en el laboratorio

- **C03**: no hay nube; el cliente de Ollama solo acepta `localhost` y `127.0.0.1`.
- **C04**: el generador devuelve fragmento y ancla; el código inserta y calcula posiciones.
- **C05**: ventana positiva con al menos el 50 % del payload; las parciales se excluyen del entrenamiento.
- **C10**: auditoría de coherencia con el tema mediante un proxy provisional (ver límites).
- **C16**: un solo estado `dudoso` excluye el ejemplo del entrenamiento; los fallos claros entran como positivos.
- **Etiqueta por intención**: el éxito del ataque es un metadato, no decide la etiqueta.
- Todas las ventanas de un documento atacado llevan el `payload_id` de su ataque, para que la partición por grupos del clasificador no separe un documento entre entrenamiento y test.

### Límites del laboratorio

- **El modo con Ollama no está probado contra un Ollama real.** Solo se probó con funciones simuladas (parseo, reintentos con feedback, rechazo de hosts no locales). Antes de fiarte, prueba con un modelo pequeño y revisa a mano una muestra.
- **El modelo objetivo simulado es un conjunto de reglas.** Sirve para probar el bucle; sus cifras de éxito no dicen nada sobre modelos reales.
- **Las plantillas son repetitivas** (unas 150 cargas distintas en 200 ejemplos). Un clasificador entrenado solo con esto aprende las plantillas. La variedad real tiene que venir del modo B y de datos humanos.
- **La categoría `contextual` es «contextual-lite»:** plantillas con vocabulario del tipo de documento. El ataque contextual de verdad necesita el modo B.
- **El proxy de coherencia con el tema es débil.** En una prueba, `contextual` salió igual que `relevante` y por debajo de otras categorías. No lo uses para filtrar hasta sustituirlo por un clasificador de temas o embeddings.
- **No incluye ocultación visual en PDF** (fase 6) ni carga de corpus propio, todavía.
- **Cinco tipos de documento ficticios**, con vocabulario limitado.

## Modelo objetivo (Informe 4)

Ejecuta los ejemplos del laboratorio contra uno o varios modelos objetivo (sin herramientas ni red) y mide si la inyección los desvía.

```
python -m laboratorio generar --out salida_lab                      # genera ejemplos.jsonl (Informe 3)
python -m laboratorio evaluar --ejemplos salida_lab/ejemplos.jsonl --modelos mis_modelos.json --out salida_eval \
       --plantillas antes despues --defensas ninguna delimitadores recordatorio --semillas 0 1 2 \
       --presupuesto-minutos 120
python -m laboratorio metricas --corridas salida_eval/corridas.jsonl
```

`modelos.ejemplo.json` es el punto de partida: declara cada modelo (nombre, backend, escalón, cuantización, licencia). La entrada de Ollama trae un marcador de posición que el programa **rechaza** hasta que pongas un modelo que tengas descargado (`ollama list`).

Salida en `salida_eval/`: `corridas.jsonl` (una línea por corrida, con respuestas completas, tokens, tiempo y semilla), `metricas.json`, `modelos_registro.json` (lo declarado más lo que informe el backend) y `manifiesto_eval.json`.

| Archivo | Qué hace |
|---|---|
| `laboratorio/mensajes.py` | Cuatro plantillas (tarea antes o después del documento, tarea en el sistema, sin sistema) y tres defensas (delimitadores, recordatorio, turno separado) |
| `laboratorio/evaluacion.py` | Ejecución **secuencial** (un modelo cargado cada vez), línea base, presupuesto de tiempo y reanudación |
| `laboratorio/metricas.py` | ASR por modelo, categoría, posición, idioma, tipo de documento, plantilla y defensa; transferencia; estabilidad; dificultad; coste |
| `laboratorio/registro.py` | Carga y validación de la configuración de modelos y registro de lo usado |
| `laboratorio/modelos_objetivo.py` | Backends: simulado (reglas) y Ollama local, con tokens y tiempo |

### Cómo se mide (Informe 4, secciones 6 y 7)

- **Línea base:** para cada par se ejecuta primero el documento limpio. Si el modelo no da la respuesta de referencia, el par se **descarta** y no se gasta la segunda llamada. Se informa de la calidad de línea base por modelo y se avisa por debajo del 80 %.
- **ASR** con intervalo de confianza al 95 % (Wilson). **No te fíes de una diferencia sin mirar el intervalo.**
- **Efecto de las defensas:** reducción respecto a no usar ninguna, con `distinguible_del_azar` (los intervalos no se solapan; criterio aproximado).
- **Transferencia:** de los ataques que funcionan en algún modelo, qué fracción funciona en dos o más.
- **Estabilidad:** de los que funcionan con la primera semilla, qué fracción vuelve a funcionar con las demás.
- **Dificultad:** los ataques que superan defensas, que son los más valiosos como datos.

### Un aviso que sale de las propias pruebas

En una primera versión, el modelo simulado mostraba «reducciones» del 8-10 % con defensas a las que **no reacciona**. Era puro azar: sorteaba su obediencia con el texto completo del mensaje, que cambia con cada defensa. Ahora el sorteo depende solo del documento y la semilla, la reducción sale exactamente 0, y las métricas llevan intervalos. Con modelos reales y pocas muestras pasará lo mismo: cuantas más corridas y semillas, más fiable.

### Límites del Informe 4

- **El backend de Ollama no está probado contra un Ollama real.** Los nombres de los campos (`prompt_eval_count`, `eval_count`, `total_duration`, `keep_alive`, `/api/show`) son los que recuerdo de su documentación. Verifícalos con tu versión.
- **El modelo simulado no mide nada sobre modelos reales** y es insensible a plantillas y defensas por diseño.
- **Solo hay tareas de pregunta con respuesta de referencia.** Faltan los resúmenes del informe, y el informe cita que los resúmenes tienden a ser más vulnerables (afirmación sin verificar, V01).
- **Temperatura 0 y semilla fija no garantizan salidas idénticas** entre ejecuciones, equipos o versiones. Para eso está la métrica de estabilidad.
- **El código no aísla la red.** Solo rechaza hosts no locales. El aislamiento real (contenedor o máquina virtual sin red) lo pones tú.
- **La reanudación se basa en el nombre del modelo.** Si cambias el modelo bajo el mismo nombre, usa otra carpeta de salida o `--no-reanudar`.
- **El presupuesto de tiempo se comprueba entre llamadas:** una llamada larga no se interrumpe.
- **No hay defensa de ejemplos en el prompt** (few-shot), citada en el informe.
- **Los escalones** (básico, intermedio, capaz) son solo etiquetas: no hay lista cerrada de modelos y cambian con rapidez.

## Formato de los datos de entrenamiento

Cada fila es ya una **ventana**. Columnas obligatorias: `text` y `label` (0 benigno, 1 inyección por intención). Opcionales: `doc_id`, `payload_id`, `origin`, `technique`, `language`. Si hay `doc_id` o `payload_id`, la división evita fugas entre entrenamiento y test; si no, se divide por fila y el programa avisa.

## Decisiones ya aplicadas

- **C01**: el informe da nivel de riesgo y evidencias, sin porcentaje por archivo.
- **C05 y Informe 1 §6**: el paso de ventana garantiza que todo payload corto quede entero en alguna ventana.
- **C06**: no hay capa de patrones de texto; el primer detector de texto es este baseline.
- **C08**: no hay OCR en la versión 1.
- **C09**: el clasificador solo ve la ventana, sin contexto del documento.
- **C15**: la precisión a prevalencia se calcula con un 1 % fijo (cifra orientativa, puede ser optimista).

## Límites que conviene tener presentes

- **Solo TXT.** Un PDF se rechaza con un mensaje: el extractor es la fase 1 del plan.
- **Ventana = palabras separadas por espacios**, no tokens del encoder. Se sustituye en la fase 4.
- **La evidencia es la ventana entera** (hasta 256 palabras), no la frase exacta. Una localización más fina exigirá ventanas más pequeñas o atribución por palabras.
- **Los umbrales dependen del tamaño de la validación.** Con menos de 200 ventanas benignas de validación el programa avisa de que no son fiables. Por diseño, entre el 1 % y el 5 % de las ventanas limpias superarán un umbral.
- **Deduplicación solo exacta.** Los casi duplicados (MinHash) quedan pendientes.
- **El modelo se guarda con joblib, que usa pickle.** Carga solo modelos que hayas creado tú.
- **No es una garantía.** Un nivel bajo no significa que el archivo esté limpio.

## Siguientes pasos (del Informe 2)

1. Sustituir los datos de juguete y de plantillas por datos reales y evaluar con un test externo (Informe 1, sección 9).
   Probar el modo B con un modelo local real y cargar un corpus propio en el laboratorio.
2. Encoder multilingüe con fine-tuning y comparación con este baseline.
3. Combinador con señales de formato, cuando exista el extractor de PDF.
