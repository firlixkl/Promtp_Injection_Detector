# Informe 6: Reparto de trabajo y estructura del ecosistema

Informe técnico sobre cómo se organiza el ecosistema completo: qué componentes existen, qué hace cada uno, qué trabajo recae en la persona responsable del proyecto y qué trabajo se delega en modelos, cómo se interconectan y en qué orden se construyen.

## 1. Visión general

El ecosistema tiene dos mitades que comparten datos y se retroalimentan:

- **Laboratorio** (offline, solo para generar y evaluar datos): corpus benigno, atacante, modelo objetivo, juez y filtro.
- **Producto** (el escáner que usa una persona): extractor, normalizador, clasificador, combinador e informe.

El vínculo entre ambos es el **dataset versionado**: el laboratorio lo produce, el producto lo consume para entrenarse, y las debilidades que el producto muestra vuelven al laboratorio como nuevas rondas.

```
  LABORATORIO                                  PRODUCTO
  corpus benigno  -->  atacante  -->  objetivo  -->  juez
        |                                           |
        +--------->  filtro y dataset versionado <--+
                              |
                      entrenamiento (clasificador + combinador)
                              |
                        modelo versionado
                              |
   archivo --> extractor --> normalizador --> ventanas --> clasificador --> combinador --> informe
                              ^
   fallos y evasiones --------+--> nueva ronda en el laboratorio
```

## 2. Principios de reparto

1. **Los humanos deciden criterios; los modelos ejecutan volumen.** Las reglas de etiquetado, las categorías de ataque, los objetivos permitidos, los umbrales y la revisión de calidad los fija la persona. Los modelos generan, prueban y filtran.
2. **Lo determinista antes que lo generativo.** Cualquier tarea que pueda resolverse con código (extracción, normalización, deduplicación, comprobación de canarios) se hace con código, no con un modelo.
3. **Ningún modelo se valida a sí mismo.** Cada componente generativo se mide contra datos etiquetados a mano.
4. **Todo versionado.** Datos, prompts, modelos, umbrales y resultados llevan versión para poder reproducir y comparar.
5. **Aislamiento.** El laboratorio corre sin red ni herramientas y solo con datos ficticios. El juez también es local.

## 3. Componentes y responsables

| Componente | Qué es | Responsable | Informe |
|---|---|---|---|
| Reglas de etiquetado | Criterios de qué es positivo, negativo y ambiguo | **Persona** | 1 |
| Categorías y objetivos de ataque | Lista cerrada de objetivos inocuos | **Persona** | 3 |
| Corpus benigno | Documentos reales o ficticios de los dominios objetivo | **Persona** recopila; código procesa | 1 |
| Extractor y normalizador | Código que saca tramos con procedencia y crea ventanas | **Código** (desarrollo de la persona o con asistente de programación) | 1, 2 |
| Generador por plantillas | Inserta payloads con mutaciones | **Código** | 3 |
| Generador iterativo | Modelo local que escribe ataques contextuales | **Modelo** | 3 |
| Modelo objetivo | Víctima sin herramientas | **Modelo** | 4 |
| Comprobadores deterministas | Verifican canarios, cifras, idioma | **Código** | 3, 5 |
| Juez LLM | Casos ambiguos | **Modelo**, validado por la persona | 5 |
| Filtro de duplicados y diversidad | Hash, similitud, cuotas | **Código** | 3 |
| Conjunto dorado | Muestra etiquetada a mano | **Persona** | 5 |
| Revisión de muestras | Auditoría de calidad de cada lote | **Persona** | 3, 5 |
| Entrenamiento | Clasificador y combinador | **Código** con decisiones de la persona | 2 |
| Evaluación | Pruebas externas, por familia, con prevalencia realista | **Código**; interpretación de la **persona** | 2 |
| Aplicación y README | Producto y documentación | **Persona** con apoyo de asistentes | 7 y README |

## 4. Trabajo de la persona

Es lo que no debe delegarse, porque define la calidad y la seguridad del conjunto.

1. **Escribir las reglas de etiquetado** y revisarlas cuando aparezcan casos nuevos.
2. **Redactar la lista de categorías de ataque y objetivos inocuos.** Es la mayor fuente de diversidad y el control de seguridad principal.
3. **Recopilar el corpus benigno** de los dominios reales, incluyendo negativos difíciles (guías, manuales, recetas, artículos sobre seguridad).
4. **Etiquetar a mano el conjunto dorado** para medir al juez, y una muestra de cada lote generado.
5. **Revisar los lotes del laboratorio** antes de aceptarlos: calidad, inocuidad, diversidad.
6. **Decidir umbrales** de riesgo según los costes de falsos positivos y negativos.
7. **Interpretar los resultados**: qué familias fallan, qué idiomas, qué documentos.
8. **Verificar licencias** de datasets y modelos antes de usarlos o redistribuirlos.
9. **Decidir cuándo escalar** (nuevos formatos, extensión de navegador, publicación).

Orden de magnitud aproximado: unas horas para las reglas y categorías, un esfuerzo continuo pero moderado para las revisiones. El conjunto dorado de unos cientos de ejemplos es la tarea manual más pesada.

## 5. Trabajo de los modelos y de las herramientas automatizadas

| Tarea | Quién | Notas |
|---|---|---|
| Mutar y colocar payloads | Código | Sin modelo; masivo y barato |
| Escribir ataques contextuales | Modelo generador local | Con categoría y objetivo dados por la persona |
| Responder a documentos | Modelos objetivo locales | Sin herramientas ni red |
| Verificar éxito | Código primero; juez LLM en ambiguos | Veredicto del juez como metadato, no como etiqueta |
| Traducir y ofuscar datos | Código y modelo de traducción | Evaluar calidad por muestreo |
| Generar PDFs sintéticos con ocultación | Código con librería de PDF | Verificar que el extractor recupera los estilos |
| Deduplicar y balancear | Código | Hash, similitud, cuotas |
| Entrenar y evaluar | Código en GPU local o Colab/Kaggle | Reportes automáticos |
| Asistencia de programación | Asistente de IA | Para escribir y depurar código; la persona revisa |

## 6. Flujos de datos entre componentes

### Flujo 1: Construcción del dataset

1. La persona aporta corpus benigno, reglas, categorías y objetivos.
2. El extractor y el normalizador convierten el corpus en ventanas.
3. El generador por plantillas y el iterativo producen positivos con posiciones.
4. El modelo objetivo procesa los documentos; los comprobadores y el juez registran resultados. Se ejecuta por etapas, con un modelo cargado cada vez.
5. El filtro elimina duplicados y aplica cuotas de diversidad.
6. La persona revisa una muestra y aprueba o rechaza el lote.
7. Se publica una versión del dataset (con identificador y registro de origen).

### Flujo 2: Entrenamiento

1. Se lee una versión fija del dataset y se divide por documento y por payload.
2. Se entrena el baseline y el encoder; se entrena el combinador.
3. Se calibra con un conjunto aparte y se fijan umbrales.
4. Se evalúa con test externo, por familia y con prevalencia realista.
5. Se publica el modelo versionado con su informe de evaluación.

### Flujo 3: Ronda adversarial

1. El laboratorio genera ataques contra la versión actual del detector.
2. Se separan los que lo evaden.
3. La persona revisa esa muestra (comprobando que son realmente ataques y que siguen siendo inocuos).
4. Se añaden al dataset como nueva versión y se vuelve al Flujo 2.

### Flujo 4: Uso del producto

Archivo, extractor, normalizador, ventanas, clasificador, combinador e informe con puntuación y evidencias (Informe 7).

## 7. Interfaces entre componentes

Contratos que permiten que cada pieza se desarrolle por separado.

- **Tramo**: unidad que produce el extractor (Informe 1, sección 4.1).
- **Ventana**: unidad que consumen el entrenamiento y el clasificador (Informe 1, sección 4.2).
- **Registro de ejemplo del laboratorio**: documento original y modificado, posiciones, categoría, técnica, objetivo, resultados de comprobador y juez, estado (Informe 3, sección 10).
- **Versión de dataset**: identificador, fecha, fuentes, recuento por clase, técnica e idioma, y registro de licencias.
- **Versión de modelo**: pesos, versión del dataset de entrenamiento, umbrales, informe de evaluación.
- **Informe del escáner**: formato de salida de la aplicación (Informe 7).

Formatos: parquet o JSONL para datos; JSON para informes y configuraciones; ficheros de configuración versionados junto al código.

## 8. Estructura de repositorio propuesta

Se describe en palabras: un repositorio con directorios separados para extracción y normalización, para el laboratorio (generadores, objetivos, comprobadores, juez y filtros), para el entrenamiento (scripts y configuraciones), para la aplicación y su interfaz de línea de comandos, para pruebas automáticas, para documentación con estos informes, y para datos con un registro de versiones (los datos pesados no se suben al repositorio, solo sus descripciones y scripts de reconstrucción). Los datos de ataque generados no se publican sin revisión.

## 9. Orden de construcción

| Fase | Contenido | Resultado verificable |
|---|---|---|
| 0 | Reglas de etiquetado, categorías, objetivos inocuos, verificación de licencias | Documento de criterios aprobado |
| 1 | Extractor y normalizador para PDF y TXT, con procedencia | Extrae tramos y ventanas de PDFs de prueba con posiciones correctas |
| 2 | Corpus benigno y primer dataset por plantillas (modo A) | Dataset versionado con división por documento y payload |
| 3 | Baseline TF-IDF y evaluación externa con BIPIA | Primeras métricas honestas |
| 4 | Encoder multilingüe, calibración y umbrales | Modelo versionado con informe |
| 5 | Bucle mínimo del laboratorio: un generador, un objetivo, comprobador determinista | Datos contextuales de calidad revisada |
| 6 | PDFs sintéticos con ocultación y combinador de señales de formato | Detección de texto oculto medida |
| 7 | Conjunto dorado, juez LLM validado y auditoría de coherencia con clasificador de temas | Juez con acuerdo medido |
| 8 | Rondas adversariales | Ataques evasores incorporados |
| 9 | Aplicación con informe y README | Producto utilizable |
| 10 | Opcional: señal de tema en el producto, OCR, nuevos formatos, extensión de navegador, servicio local | Según resultados |

Cada fase debe terminar con algo medible antes de pasar a la siguiente. Si la fase 3 ya muestra que el baseline falla en el test externo, es más urgente mejorar los datos que construir el laboratorio completo.

## 10. Riesgos de organización

| Riesgo | Mitigación |
|---|---|
| Construir el laboratorio completo antes de tener un detector base | Seguir el orden de fases; el laboratorio llega después del baseline |
| Delegar en modelos decisiones que son de criterio | Mantener reglas, categorías y umbrales en manos de la persona |
| Datos sin versión | Versionado obligatorio desde la fase 2 |
| Alcance excesivo | Mantener PDF y TXT hasta cerrar la fase 9 |
| Carga manual excesiva | Limitar el conjunto dorado a un tamaño manejable y ampliarlo después |
| Cuotas gratuitas cambiantes | Basar el sistema en modelos locales; usar la nube solo como apoyo |
| Contenido peligroso en el laboratorio | Lista cerrada de objetivos y revisión de lotes antes de aceptarlos |
