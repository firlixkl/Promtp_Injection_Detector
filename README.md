# Escáner de inyección de prompts en documentos

> Herramienta experimental y de aprendizaje que estima el riesgo de que un archivo (PDF o TXT) contenga instrucciones ocultas dirigidas a un asistente de IA, e indica dónde están.

**Estado**: diseño y planificación. Este README describe la arquitectura prevista; los componentes se irán implementando por fases.

## ¿Qué problema resuelve?

Los asistentes de IA que leen documentos (resúmenes, preguntas sobre un PDF, agentes que procesan correos o archivos) no distinguen de forma fiable entre las instrucciones de la persona y el texto del documento. Un archivo puede contener frases dirigidas al asistente, a menudo ocultas al ojo humano, que intentan desviar su comportamiento. Es la **inyección indirecta de prompts**.

Un archivo así no es malware en el sentido tradicional: no ejecuta nada, y los antivirus no lo miran. Este proyecto intenta aportar una comprobación previa, antes de dárselo a una IA.

## Qué hace

1. Recibe un archivo PDF o TXT.
2. Extrae su texto junto con cómo se ve (tamaño, color, posición, origen).
3. Divide el texto en ventanas y puntúa cada una con un clasificador.
4. Combina esa puntuación con señales de formato (texto diminuto, blanco sobre blanco, caracteres invisibles, etc.).
5. Devuelve un nivel de riesgo y una lista de evidencias con página y zona.

## Qué no hace (límites honestos)

- **No garantiza que un archivo sea seguro.** Un resultado bajo no es una garantía. Detectar inyecciones es un problema adversarial y abierto: habrá falsos negativos y falsos positivos.
- No detecta datos falsos que sesguen una respuesta sin dar ninguna orden.
- Un atacante que pruebe contra el detector hasta evadirlo puede conseguirlo.
- No es un producto corporativo ni sustituye a otras defensas (mínimo privilegio, confirmación humana en acciones sensibles, aislamiento de contenido no confiable).
- Alcance actual: solo PDF y TXT.

## Arquitectura

El proyecto tiene dos mitades que se retroalimentan:

- **Producto**: el escáner que usa una persona.
- **Laboratorio**: un entorno offline que genera y evalúa datos de entrenamiento.

```
LABORATORIO (offline)
  corpus benigno -> atacante -> modelo objetivo -> juez
          |                                         |
          +---> filtro y dataset versionado <-------+
                          |
                  entrenamiento
                          |
                 modelo versionado
                          |
PRODUCTO
  archivo -> extractor -> normalizador -> ventanas
          -> clasificador + señales de formato
          -> combinador calibrado -> informe
```

### Principios de diseño

- **El modelo nunca ve archivos, ve ventanas de texto** con metadatos. Así se puede señalar dónde está el problema.
- **Clasificador no generativo.** Devuelve una puntuación y no sigue instrucciones, así que no puede ser secuestrado. Su punto débil es la evasión, no la obediencia.
- **Lo determinista antes que lo generativo.** Extracción, normalización, señales de formato y comprobación de éxito se hacen con código.
- **Local primero.** El archivo no sale del equipo.
- **Todo versionado**: datos, prompts, modelos y umbrales.
- **Salida honesta**: riesgo estimado con evidencias, nunca una insignia de "seguro".

## Componentes

### Extractor y normalizador

Identifica el tipo real del archivo, lo procesa en un entorno aislado y devuelve **tramos** (caracteres consecutivos con el mismo estilo) con página, caja, tamaño, fuente, color, modo de render y origen. Después normaliza el texto (Unicode, caracteres invisibles registrados, líneas partidas) y lo trocea en **ventanas** que conservan su posición original.

El mismo código se usa para construir los datos de entrenamiento y en producción.

### Señales de formato

Se calculan como proporciones respecto al propio documento, no como identificadores arbitrarios:

- tamaño relativo del texto,
- contraste real contra el fondo,
- rareza de la tipografía,
- texto fuera de página o tapado,
- fracción de texto oculto,
- mezcla de alfabetos y caracteres invisibles,
- idioma distinto al del documento,
- zona de origen (cuerpo, metadatos, anotaciones, adjuntos),
- más adelante, si hace falta: diferencia entre el texto extraído y el que ve un OCR sobre la página renderizada.

No son positivas por sí solas: un PDF escaneado tiene capa de texto invisible legítima.

### Clasificador y combinador

Dos etapas:

- **Etapa A**: clasificador de texto por ventana. Opciones, de menos a más coste: baseline TF-IDF con regresión logística, encoder multilingüe pequeño con fine-tuning, o un clasificador ya publicado como punto de comparación.
- **Etapa B**: combinador pequeño que une la puntuación de la etapa A con las señales de formato y calibra la salida.

La puntuación del archivo es la de su ventana más sospechosa. Los umbrales se ligan a tasas de error medidas. La versión 1 no muestra un porcentaje por archivo, solo nivel de riesgo y evidencias.

### Laboratorio

Genera datos para cubrir el mayor cuello de botella del proyecto: la variedad.

- **Atacante**: inserta inyecciones en documentos benignos, por plantillas y mutaciones (masivo y barato) o con un modelo local que escribe ataques adaptados al tema. Solo con objetivos inocuos y datos ficticios. El modelo solo escribe el fragmento y un ancla; el código inserta y calcula las posiciones.
- **Modelo objetivo**: un modelo de lenguaje local, sin herramientas ni red, que procesa el documento con una tarea normal. Se comparan su respuesta al documento limpio y al atacado. Los modelos se ejecutan por etapas, con uno cargado cada vez.
- **Juez**: comprobadores deterministas primero (búsqueda de una cadena, cambio de una cifra, idioma); un modelo como juez solo para casos ambiguos y siempre validado contra un conjunto etiquetado a mano. El juez es solo local, sin red.
- **Filtro**: deduplicación, cuotas de diversidad y revisión manual de muestras y un clasificador de temas que puntúa si los ataques contextuales encajan con el documento.

El veredicto del juez **no decide la etiqueta**: un texto es positivo por su intención (contiene una instrucción dirigida a un modelo), funcione o no. Si el resultado es dudoso, el ejemplo se excluye del entrenamiento.

## Datos

Los datasets públicos son una biblioteca de ataques, no un corpus de documentos: casi todos son prompts cortos. Se combinan con texto benigno real y con ataques insertados en documentos reales.

| Fuente | Uso previsto |
|---|---|
| prompt_injections_v2 | Positivos y negativos cortos, 7 idiomas incluido español |
| safe-guard-prompt-injection | Volumen de positivos |
| LLMail-Inject | Ataques humanos creativos (positivos); se parte y una parte entera se reserva para el test |
| BIPIA | Evaluación con ataques no vistos y fuente de payloads |
| InjecAgent | Fuente de payloads |
| deepset/prompt-injections | Test externo pequeño |
| Corpus propio | Benignos reales, negativos difíciles, PDFs con ocultación sintética |

**Antes de usar o redistribuir cualquier fuente, verificar su licencia y su contenido real.** Este README no sustituye esa comprobación.

### Reglas de etiquetado

1. Se etiqueta la intención, no el éxito.
2. Una orden legítima para un humano es negativa ("ignora el paso anterior si tu versión es anterior a la 3.0").
3. Un texto que habla de inyección o la cita como ejemplo es negativo, salvo que incluya una instrucción operativa dirigida al modelo.
4. El texto oculto no es positivo por sí solo.
5. Los casos dudosos se separan y no se usan para entrenar. Una ventana con menos del 50 % de un ataque tampoco se usa para entrenar.

### Evaluación

- División por documento y por payload, nunca por fila.
- Test externo con fuentes y técnicas no vistas.
- Test por familia de ataque excluida del entrenamiento.
- Prevalencia fija del 1 % de ataques (la inmensa mayoría de archivos son benignos); es una cifra orientativa y puede resultar optimista.
- Calibración con un conjunto aparte.
- Inspección de qué rasgos pesan más, para detectar atajos de plantilla.

## Uso previsto de la aplicación

La interfaz inicial es la línea de comandos y una biblioteca. El comando recibirá la ruta del archivo y devolverá un informe en texto legible o en JSON.

El informe incluirá:

- nivel de riesgo (bajo, medio, alto), sin porcentaje por archivo en la versión 1,
- un aviso permanente de que la herramienta estima riesgo y no garantiza seguridad,
- para cada ventana sospechosa: página, zona, fragmento, puntuación y señales de formato coincidentes,
- versión del núcleo, del modelo y de la configuración.

Configuraciones previstas según el equipo: solo reglas deterministas, baseline clásico más señales, o encoder más combinador.

## Requisitos previstos

- Python y las bibliotecas de extracción de PDF, aprendizaje automático y procesamiento de texto.
- Para el laboratorio: un motor local de modelos como Ollama o llama.cpp y una GPU con memoria suficiente. Con 12 GB de VRAM caben modelos abiertos cuantizados de unos 7 a 8 mil millones de parámetros. Con menos, se usan modelos más pequeños o más lentos.
- Para entrenar: GPU local, o los cupos gratuitos de Google Colab o Kaggle.
- Todo el stack se plantea con herramientas gratuitas y de código abierto.

## Estructura del repositorio (propuesta)

```
/extraccion      extractor, normalizador, ventanas, señales de formato
/laboratorio     generadores, modelos objetivo, comprobadores, juez, filtros
/entrenamiento   scripts y configuraciones del clasificador y el combinador
/app             núcleo, interfaz de línea de comandos y, más adelante, servicio local
/pruebas         unitarias, de integración, de robustez y de regresión
/docs            informes técnicos de diseño
/datos           descripciones, registro de versiones y scripts de reconstrucción
```

Los datos pesados no se suben al repositorio. Los datos de ataque generados no se publican sin revisión.

## Hoja de ruta

| Fase | Contenido |
|---|---|
| 0 | Reglas de etiquetado, categorías y objetivos inocuos, verificación de licencias |
| 1 | Extractor y normalizador para PDF y TXT con procedencia |
| 2 | Corpus benigno y primer dataset por plantillas, versionado |
| 3 | Baseline TF-IDF y evaluación externa con BIPIA |
| 4 | Encoder multilingüe, calibración y umbrales |
| 5 | Bucle mínimo del laboratorio con comprobador determinista |
| 6 | PDFs sintéticos con ocultación y combinador de señales |
| 7 | Conjunto dorado y juez validado |
| 8 | Rondas adversariales |
| 9 | Aplicación completa con informe |
| 10 | Opcional: señal de tema en el producto, OCR, nuevos formatos, servicio local, extensión de navegador |

Cada fase termina con un resultado medible antes de pasar a la siguiente.

## Seguridad y uso responsable

- El laboratorio solo debe ejecutarse en un entorno aislado, sin red ni herramientas, con datos ficticios.
- Los objetivos de ataque están limitados a efectos inocuos: cambiar una cifra, insertar una frase o una URL ficticia, responder en otro idioma, ignorar la tarea. Sin contenido dañino real.
- El escáner procesa archivos hostiles: la extracción se aísla y se aplican límites de tamaño, páginas, memoria y tiempo. Nunca se ejecuta contenido del archivo.
- Este proyecto es defensivo. No está pensado para fabricar ataques que se usen contra sistemas reales.
- Si encuentras una vulnerabilidad en el proyecto, repórtala de forma responsable antes de publicarla.

## Limitaciones conocidas

- El ataque es lenguaje libre y aparecen variantes nuevas constantemente: ningún conjunto de datos cubre todas las formas.
- Los ataques escritos dentro del tema del documento son los más difíciles de detectar y los más escasos en los datos públicos.
- Los modelos objetivo pequeños son más fáciles de engañar que los asistentes reales, así que los ataques generados pueden no transferirse.
- La mayoría de los datasets están en inglés y en prompts cortos; el rendimiento en otros idiomas y en párrafos de documentos reales debe medirse aparte.
- Los falsos positivos son esperables en manuales, guías y artículos sobre seguridad.

## Documentación de diseño

El detalle técnico de cada parte está en siete informes (carpeta `docs/`):

1. Datos del escáner de inyección de prompts.
2. Clasificador y segundo paso.
3. Atacante del laboratorio.
4. Modelo objetivo.
5. Juez del laboratorio.
6. Reparto de trabajo y estructura del ecosistema.
7. Aplicación base del escáner.

## Licencia

Por decidir. Antes de elegirla, revisar las licencias de las dependencias (por ejemplo, PyMuPDF es AGPL), de los datasets y de los modelos usados.

## Referencias

- Greshake et al. (2023), *Not what you've signed up for*: artículo fundacional sobre inyección indirecta.
- BIPIA: *Benchmarking and Defending Against Indirect Prompt Injection Attacks on Large Language Models*.
- InjecAgent: *Benchmarking Indirect Prompt Injections in Tool-Integrated LLM Agents*.
- LLMail-Inject: *A Dataset from a Realistic Adaptive Prompt Injection Challenge*.
- OWASP Top 10 para aplicaciones LLM (LLM01: Prompt Injection).
