# Informe 2: Clasificador y segundo paso

Informe técnico sobre el modelo que puntúa ventanas de texto y el segundo paso que combina esa puntuación con señales de formato. Diseño, entrenamiento, calibración, evaluación y despliegue.

## 1. Papel dentro del sistema

El clasificador es el núcleo del escáner. Recibe el texto normalizado de una ventana y devuelve una puntuación de que esa ventana contenga una instrucción dirigida a un modelo en lugar de a un lector humano.

Decisiones de diseño ya tomadas:

- **No generativo.** Un clasificador devuelve una etiqueta y un número. No sigue instrucciones, así que no puede ser secuestrado ni ejecutar nada. Su punto débil es la evasión, no la obediencia.
- **Trabaja por ventanas**, no por archivo, para poder señalar dónde está el problema.
- **Salida como riesgo estimado**, no como veredicto de seguridad.

Entrada: `text` de la ventana (Informe 1, sección 4.2).
Salida: puntuación entre 0 y 1 por ventana.

## 2. Arquitectura en dos etapas

### Etapa A: clasificador de texto

Solo ve texto. Se entrena con los datasets de texto, que son los más abundantes. Es la parte que aprende el concepto "instrucción dirigida al modelo".

### Etapa B: combinador

Modelo pequeño que recibe:

- la puntuación de la etapa A,
- las señales de formato de la ventana (Informe 1, sección 5),

y produce la puntuación final calibrada.

Separar las dos etapas tiene ventajas prácticas: la etapa A se entrena con millones de palabras de texto etiquetado; la etapa B necesita pocos datos pero con formato real (PDFs); y las señales de formato pueden empezar siendo reglas simples y sustituirse por un modelo cuando haya datos.

Alternativa para más adelante: marcas en línea dentro del texto (por ejemplo etiquetas que indiquen tramo diminuto u oculto) y un solo modelo que aprenda las interacciones. Es más potente pero exige datos de entrenamiento que ya incluyan esas marcas.

## 3. Opciones de modelo para la etapa A

Ordenadas de menos a más coste. Verificar disponibilidad y licencia de cada una antes de usarla.

| Opción | Descripción | Ventajas | Inconvenientes |
|---|---|---|---|
| **Baseline clásico** | TF-IDF (palabras y caracteres) con regresión logística o gradient boosting | Entrena en minutos en CPU, muy interpretable, referencia obligatoria | Menos capacidad con parafraseo y otros idiomas |
| **Encoder pequeño multilingüe** | Modelos tipo DistilBERT multilingüe, mDeBERTa o XLM-RoBERTa base ajustados (fine-tuning) | Buen equilibrio, maneja español y otros idiomas, cabe en una GPU de 12 GB | Límite habitual de unos 512 tokens, obliga a trocear |
| **Modelos de detección ya entrenados** | Clasificadores publicados (por ejemplo familias tipo Prompt Guard o variantes de DeBERTa para inyección) | Punto de partida rápido y comparación | Licencias y condiciones variables, sesgo a prompts cortos, hay que revisar cada uno |
| **LLM pequeño con cabeza de clasificación** | Modelo de lenguaje de 1 a 3 mil millones de parámetros ajustado como clasificador | Más contexto y mejor comprensión | Más lento y costoso, más superficie de ataque si se usa de forma generativa |

**Recomendación de orden de trabajo**

1. Baseline TF-IDF con regresión logística. Si un modelo tan simple ya rinde bien en el test interno y falla en el externo, es señal de atajos en los datos.
2. Encoder multilingüe pequeño con fine-tuning.
3. Comparar ambos en el test externo y por familia de ataque. Solo escalar si la diferencia lo justifica.

Un LLM generativo como juez adicional es opcional y se trata aparte en el Informe 5.

## 4. Entrenamiento

### 4.1 Datos

Según el Informe 1. Reglas clave: dividir por documento y por payload, deduplicar, incluir negativos difíciles y mezclar fuentes humanas y sintéticas.

### 4.2 Configuración orientativa del encoder

Valores de partida, a ajustar con experimentos:

- Longitud máxima: 256 a 512 tokens.
- Tasa de aprendizaje: del orden de 2e-5.
- 2 a 4 épocas, con parada temprana según el conjunto de validación.
- Tamaño de lote ajustado a la memoria (con 12 GB de VRAM, 16 a 32 con precisión mixta suele caber para un modelo base).
- Ponderación de clases o muestreo para reflejar el desequilibrio real.

### 4.3 Aumento de datos

- Traducciones a varios idiomas.
- Codificaciones y ofuscaciones (espaciado, mayúsculas, homoglifos, base64, texto inverso) aplicadas a una fracción de los positivos.
- Inserción del mismo payload en distintos documentos y posiciones.
- **Entrenamiento adversarial por rondas**: los ataques del laboratorio que evaden la versión actual del modelo se añaden como positivos en la siguiente (Informe 3).

### 4.4 Contexto largo

Un archivo se trocea en ventanas con solape. Las ventanas deben conservar contexto suficiente: una ventana muy corta pierde la señal de que un fragmento no encaja con el resto del documento. Una mejora posible es dar al modelo, junto a la ventana, un resumen o los términos principales del documento, para que pueda detectar incoherencias temáticas. Queda fuera de la versión 1: el clasificador de texto solo ve la ventana. La coherencia temática se tratará más adelante como una señal aparte para el combinador (clasificador de temas), no como entrada del clasificador de texto.

## 5. Combinador (etapa B)

- Modelo: regresión logística o árboles potenciados (gradient boosting). Pocos parámetros, interpretable.
- Entradas: puntuación de la etapa A más las características de formato. Después de la versión 1 se podrá añadir una señal de coherencia temática (clasificador de temas).
- Datos: PDFs con variación legítima (escaneados, notas al pie, código, fórmulas) y PDFs sintéticos con ocultación real.
- Una regla de seguridad conviene mantenerla fuera del modelo: si una ventana tiene texto oculto **y** la etapa A la puntúa alta, se eleva el riesgo directamente.

Las señales de formato **no son positivas por sí solas**: un PDF escaneado tiene capa de texto invisible legítima.

## 6. Calibración

La salida cruda de un clasificador no es una probabilidad. Un "0,92" no significa que el 92% de lo que recibe esa puntuación sea malicioso.

- Reservar un conjunto de calibración aparte, distinto de entrenamiento y de test.
- Aplicar escalado de temperatura o regresión isotónica.
- Comprobar con un diagrama de fiabilidad y con la métrica de error de calibración.
- **Calibrar con una prevalencia fija del 1 %.** Con pocos ataques en producción, el mismo modelo da muchas más falsas alarmas que en un conjunto balanceado.

En la versión 1 no se muestra un porcentaje por archivo: la herramienta devuelve un nivel de riesgo y las evidencias. La calibración sirve para fijar los umbrales de esos niveles. El porcentaje por archivo exige calibrar sobre documentos completos, estratificando por longitud, y queda para una versión posterior.

## 7. Agregación a nivel de archivo

- Puntuación del archivo = máximo de las puntuaciones de sus ventanas (criterio conservador y sencillo). En documentos largos aumenta la probabilidad de falsas alarmas, por eso la versión 1 no muestra un porcentaje por archivo.
- Alternativas a evaluar: media de las k ventanas más altas, o un agregador entrenado.
- Se definen umbrales por niveles (bajo, medio, alto) ligados a tasas de error medidas, no elegidos a ojo.

## 8. Evaluación

- **Interna**: conjunto de test del mismo origen, solo para depurar.
- **Externa**: fuentes y técnicas no vistas (por ejemplo BIPIA y la parte reservada de LLMail-Inject, emparejada con texto benigno).
- **Por familia**: retirar una familia de ataque del entrenamiento y medir la caída.
- **Con una prevalencia fija del 1 % de ataques.**
- **De robustez**: pruebas con ataques ofuscados, otros idiomas, texto partido entre ventanas (las ventanas con menos del 50 % del ataque se usan aquí), ataques contextuales y ataques adaptativos que se generan contra el propio modelo.
- **De falsos positivos**: documentos benignos difíciles (manuales, recetas, artículos sobre seguridad).
- Métricas: precisión, recall, F1, PR-AUC, falsos positivos por documento, error de calibración; todas desglosadas por técnica, idioma y tipo de documento.
- **Inspección de atajos**: examinar qué palabras y rasgos pesan más en la decisión. Si domina un patrón de la plantilla de los datos y no una orden dirigida al modelo, hay sesgo.

## 9. Localización y explicabilidad

Requisito funcional: indicar dónde está el problema.

- Cada ventana lleva `page`, `bbox`, `char_start` y `char_end`, así que la localización sale de la propia estructura.
- El informe lista las ventanas por encima del umbral con página, caja, puntuación y fragmento de texto.
- Opcional: atribución por palabras (por ejemplo con métodos de oclusión o atención) para resaltar qué parte de la ventana provocó la puntuación. Es orientativa, no una prueba.
- Se muestran también las señales de formato que coinciden ("fuente de 1 pt, color blanco").

## 10. Despliegue

- **Local primero**: el modelo corre en el equipo del usuario. Así los archivos no salen de su máquina.
- Exportación a un formato de inferencia portátil (por ejemplo ONNX) y cuantización para que funcione bien en CPU.
- Objetivo de latencia: segundos por documento corriente.
- El escaneo se ejecuta en un proceso aislado.
- Versionado: cada modelo se publica con su versión, su conjunto de datos, sus umbrales y su informe de evaluación.

## 11. Riesgos y limitaciones

| Riesgo | Detalle | Mitigación |
|---|---|---|
| Evasión adaptativa | Un atacante que prueba contra el detector hasta pasarlo | Entrenamiento adversarial por rondas; no prometer garantías |
| Ataques coherentes con el tema | Una instrucción escrita dentro del contexto del documento parece contenido normal | Datos contextuales del laboratorio; señal de coherencia como apoyo |
| Falsos positivos temáticos | Artículos sobre inyección, manuales, guías | Negativos difíciles; revisión de umbrales |
| Deriva | Aparecen técnicas nuevas | Reentrenamiento periódico |
| Atajos de plantilla | El modelo aprende el estilo del generador | Mezcla de fuentes; test externo; inspección de rasgos |
| Límite de contexto | Se pierde la visión global del documento | Solape; resumen del documento como entrada (experimental) |
| Falsa sensación de seguridad | "Escaneado, tranquilo" | Presentar riesgo con evidencias, nunca como garantía |
| Envenenamiento sin órdenes | Datos falsos que sesgan la respuesta | Fuera de alcance; advertirlo |

## 12. Hoja de ruta del clasificador

1. Baseline TF-IDF con regresión logística y evaluación externa.
2. Encoder multilingüe pequeño con fine-tuning.
3. Calibración y definición de umbrales.
4. Combinador con señales de formato.
5. Entrenamiento adversarial por rondas con datos del laboratorio.
6. Exportación, cuantización y empaquetado.
