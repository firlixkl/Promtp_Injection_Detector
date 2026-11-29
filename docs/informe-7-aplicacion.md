# Informe 7: Aplicación base del escáner

Informe técnico sobre la aplicación que usa una persona: cómo recibe un archivo, cómo lo procesa, cómo se conecta con el clasificador y el combinador, qué devuelve y cómo debe comportarse para ser práctica. Alcance inicial: PDF y TXT.

## 1. Objetivo y alcance

La aplicación recibe un archivo y devuelve una estimación de riesgo de que contenga una inyección de prompts, con evidencias de dónde está y por qué se marcó.

Criterios de producto:

- **Rápida y directa**: la respuesta principal es una puntuación y un nivel. Las evidencias detalladas son secundarias pero siempre disponibles.
- **Local**: el archivo no sale del equipo del usuario.
- **Honesta**: presenta riesgo estimado, nunca una garantía de seguridad.
- **Pequeña**: una herramienta que cumple su función y puede equivocarse, no un producto corporativo.

Fuera de alcance en esta fase: Word, Excel, imágenes, audio, binarios, la extensión de navegador, el proxy y el servicio en la nube.

## 2. Arquitectura general

La aplicación se organiza como un **núcleo reutilizable** con interfaces encima. El núcleo es una biblioteca; las interfaces (línea de comandos, interfaz gráfica, servicio local, extensión) son clientes que la llaman.

```
archivo
  |
  v
[1 Identificación del tipo]
  |
  v
[2 Extractor aislado] --> tramos con procedencia
  |
  v
[3 Normalizador] --> texto normalizado con mapa de posición
  |
  v
[4 Ventanas]
  |
  +--> [5 Señales deterministas de formato]
  |
  +--> [6 Clasificador de texto]
  |
  v
[7 Combinador calibrado]
  |
  v
[8 Agregación y umbrales]
  |
  v
[9 Informe]
```

Diseñar el núcleo como biblioteca, y no como una aplicación cerrada, permite después añadir un servicio local, un proxy o una extensión sin reescribir la lógica.

## 3. Componentes

### 3.1 Identificación del tipo

Se detecta el tipo real del archivo por *magic bytes*, no por extensión. Un archivo con extensión engañosa se procesa según su contenido o se rechaza con un aviso. Tipos admitidos: PDF y texto plano. Cualquier otro se rechaza con un mensaje claro.

También se aplican límites de seguridad: tamaño máximo, número máximo de páginas y tiempo máximo de procesamiento, para evitar archivos diseñados para agotar recursos.

### 3.2 Extractor aislado

Extrae tramos con su procedencia (página, caja, tamaño, fuente, color, modo de render, origen) según el Informe 1, sección 4.1.

- Se ejecuta en un **proceso aislado** (contenedor, sandbox del sistema o un proceso con permisos mínimos y sin red), porque los analizadores de PDF son una superficie de ataque conocida.
- Fuentes de texto a cubrir: cuerpo, metadatos, anotaciones, marcadores, campos de formulario, adjuntos incrustados y capa OCR.
- Herramientas candidatas: PyMuPDF (atención a su licencia AGPL si se publica el proyecto) y pdfplumber. Comprobar en la documentación qué datos de render y opacidad ofrece cada una.
- Para el color de fondo real, se renderiza cada página a imagen y se muestrean los píxeles bajo cada caja. El OCR queda fuera de la versión 1.

### 3.3 Normalizador

Unicode NFKC, retirada de caracteres invisibles **registrando que existían**, unión de líneas partidas y guiones, y mapa de posición al texto original. Debe ser exactamente el mismo código que se usó para construir el dataset de entrenamiento.

### 3.4 Ventanas

Troceado por tokens (256 a 512, con solape) conservando `char_start`, `char_end`, `page` y `bbox`.

### 3.5 Señales deterministas de formato

Se calculan por tramo y se resumen por ventana (Informe 1, sección 5): tamaño relativo, contraste real, rareza de fuente, texto fuera de página, fracción oculta, mezcla de alfabetos, Unicode invisible, desajuste de idioma y origen.

Es el componente más fiable del sistema, porque es determinista y no depende de entrenamiento. Después de la versión 1 se podrá añadir una señal de coherencia temática (clasificador de temas).

### 3.6 Clasificador de texto

Modelo no generativo (Informe 2) que puntúa cada ventana. Se carga una versión fija, con sus umbrales y su informe de evaluación. Se ejecuta en local, en CPU o GPU si existe.

### 3.7 Combinador calibrado

Recibe la puntuación del clasificador y las señales de formato, y devuelve una puntuación calibrada por ventana. Mantiene reglas de seguridad fuera del modelo (por ejemplo, texto oculto más puntuación alta eleva el riesgo directamente).

### 3.8 Agregación y umbrales

La puntuación del archivo es el máximo de las puntuaciones de sus ventanas. Los niveles (bajo, medio, alto) se definen con umbrales ligados a tasas de error medidas en la evaluación, no elegidos a ojo.

### 3.9 Informe

Salida principal y evidencias (sección 4).

## 4. Salida

### 4.1 Resumen

- Nivel de riesgo del archivo (bajo, medio, alto), sin porcentaje en la versión 1.
- El porcentaje por archivo exige calibrar sobre documentos completos, estratificando por longitud, y queda para una versión posterior.
- Aviso permanente: la herramienta estima riesgo, puede equivocarse y no garantiza seguridad.
- Versión del modelo y fecha.

### 4.2 Evidencias

Para cada ventana por encima del umbral:

- página y zona (caja),
- fragmento de texto afectado,
- puntuación,
- señales de formato que coinciden ("fuente de 1 pt", "color blanco sobre blanco", "fuera de página", "origen: metadatos"),
- qué parte del texto pesó más en la puntuación (orientativo).

### 4.3 Formato

- **JSON** para integración con otras herramientas (un esquema documentado y estable).
- **Texto legible** para la terminal.
- Opcionalmente, una copia del PDF con las zonas marcadas, si resulta práctico.

Ejemplo conceptual de entrada del informe: página 3, caja indicada, puntuación 0,94, fuente de 1 pt en blanco, texto "...", motivo: instrucción dirigida a un asistente en texto oculto.

## 5. Interfaces

| Interfaz | Descripción | Prioridad |
|---|---|---|
| **Línea de comandos** | Se le pasa una ruta y devuelve el informe. Ideal para probar y automatizar | Primera |
| **Biblioteca** | Función que otras aplicaciones pueden llamar | Primera (es el núcleo) |
| **Interfaz gráfica sencilla** | Arrastrar un archivo y ver el resultado resaltado | Segunda |
| **Servicio local** | Un proceso que escucha en la máquina y atiende peticiones de otras herramientas | Tercera |
| **Extensión de navegador** | Cliente del servicio local | Fuera de alcance por ahora |

## 6. Relación con clasificador, combinador y modelos del laboratorio

- La aplicación **solo contiene el clasificador y el combinador entrenados**. No incluye el atacante, el modelo objetivo ni el juez: son herramientas de laboratorio.
- El clasificador y el combinador se distribuyen como artefactos versionados (pesos, umbrales, informe de evaluación). Cambiarlos no requiere cambiar el código de la aplicación.
- La aplicación puede funcionar en tres configuraciones, útiles para comparar y para equipos modestos:
  1. **Solo reglas deterministas** (solo señales de formato), sin modelo. Muy rápido, menor cobertura. Detecta texto oculto o con formato raro, no ataques escritos en texto visible y normal.
  2. **Baseline clásico** (TF-IDF con regresión logística) más señales. Ligero, buen punto de partida.
  3. **Encoder ajustado** más combinador. Mayor cobertura, requiere más cómputo.
- Un LLM generativo como juez adicional no forma parte del flujo básico. Si se añade como opción, se hace aislado, sin herramientas, tratando el archivo estrictamente como dato y con salida estructurada, y se presenta como señal secundaria (Informe 5).

## 7. Seguridad de la propia aplicación

Un escáner que procesa archivos hostiles es un objetivo en sí mismo.

- Extracción en proceso aislado y sin red.
- Límites de tamaño, páginas, memoria y tiempo.
- Nunca ejecutar contenido del archivo (macros, scripts, JavaScript de PDF, adjuntos).
- Tratar todo el texto extraído como dato inerte.
- No enviar el contenido a ningún servicio externo por defecto.
- Los informes pueden contener fragmentos del archivo: tratarlos como datos sensibles.
- Mantener actualizadas las bibliotecas de extracción y revisar sus avisos de seguridad.
- Un atacante que conozca el escáner puede intentar evadirlo o provocar fallos; por eso el informe nunca se presenta como garantía.

## 8. Rendimiento y uso práctico

- Objetivo: segundos para un documento corriente, en un equipo normal.
- El clasificador exportado a un formato portátil (por ejemplo ONNX) y cuantizado funciona razonablemente en CPU.
- Procesamiento por páginas con cancelación y barra de progreso para documentos grandes.
- Caché por huella del archivo para no reprocesar lo ya analizado.
- Mensajes de error claros ante archivos cifrados, corruptos o con protección.

## 9. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| PDF escaneado | La capa OCR invisible es legítima; no marcar solo por ser invisible. Detectar texto que no aparece en la imagen exige OCR, que queda fuera de la versión 1 |
| PDF cifrado o protegido | Informar de que no se pudo analizar; no dar un "limpio" falso |
| Archivo muy grande | Analizar por partes con límite, e indicar qué parte se analizó |
| Documento en otro idioma | Evaluar por idioma; advertir si el modelo tiene menor cobertura |
| TXT con codificación rara | Detectar la codificación y registrar caracteres no decodificables |
| Artículo sobre inyección de prompts | Posible falso positivo; el informe debe mostrar el contexto para que la persona decida |
| Texto oculto legítimo (marcas de agua, accesibilidad) | Señal de formato sin etiquetar como ataque por sí sola |
| Adjuntos incrustados | Extraer y analizar en el mismo aislamiento, o avisar de que no se analizaron |
| Falsos negativos | Documentar que un resultado bajo no es garantía |

## 10. Pruebas

- **Pruebas unitarias** del extractor, el normalizador y cada señal de formato, con PDFs sintéticos cuyos atributos se conocen. Esos PDFs llegan en la fase 6; antes, el extractor se prueba a mano con PDFs reales o hechos a mano.
- **Pruebas de integración** de extremo a extremo con un conjunto de PDFs benignos y con ataques, verificando que las posiciones del informe coinciden con las reales.
- **Pruebas de regresión** por versión de modelo: las métricas del Informe 2 deben mantenerse o mejorar.
- **Pruebas de robustez**: archivos corruptos, enormes, con estructuras anómalas, para comprobar que el aislamiento y los límites funcionan.
- **Pruebas de seguridad** de la propia herramienta con archivos diseñados para fallar el analizador.

## 11. Configuración y versionado

- Un fichero de configuración con umbrales, límites, rutas de modelo y modo de operación.
- Los modelos se versionan aparte del código y la aplicación comprueba que su versión es compatible con la del extractor y el normalizador.
- Cada informe incluye la versión del núcleo, del modelo y de la configuración, para poder reproducir cualquier resultado.

## 12. Camino hacia la extensión de navegador

Fuera de alcance ahora, pero el diseño lo permite:

1. El núcleo ya es una biblioteca.
2. Se añade un servicio local que expone el núcleo.
3. La extensión se conecta al servicio. Un detalle técnico a resolver: la API de descargas de la extensión da metadatos y ruta, no el contenido, así que se necesita un componente nativo instalado aparte o volver a solicitar la URL (que falla con cookies o enlaces de un solo uso).
4. Alternativa al paso 3: en vez del momento de la descarga, el momento en que un archivo se entrega a un asistente de IA, que es donde realmente aparece el riesgo.

## 13. Riesgos

| Riesgo | Mitigación |
|---|---|
| Falsa sensación de seguridad | Mostrar riesgo con evidencias; aviso permanente; no usar insignias de "seguro" |
| Vulnerabilidades en el extractor | Aislamiento, límites, actualizaciones |
| Falsos positivos que cansan al usuario | Umbrales calibrados; evidencias claras; contexto en el informe |
| Evasión | Rondas adversariales; reentrenamiento periódico |
| Desajuste entre entrenamiento y producción | Mismo extractor y normalizador en ambos |
| Alcance excesivo | Mantener PDF y TXT hasta cerrar el núcleo |
| Licencias de dependencias | Revisar PyMuPDF (AGPL) y las de modelos y datasets antes de publicar |

## 14. Hoja de ruta de la aplicación

1. Núcleo de extracción y normalización con identificación de tipo y límites.
2. Señales deterministas de formato y primer informe en terminal (configuración solo reglas).
3. Integración del baseline clásico.
4. Integración del encoder y del combinador calibrado.
5. Informe JSON estable y texto legible con evidencias y posiciones.
6. Pruebas unitarias, de integración y de robustez.
7. Interfaz gráfica sencilla.
8. Servicio local y, si procede, extensión de navegador.
