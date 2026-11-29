# Informe 4: Modelo objetivo (el "modelo tonto")

Informe técnico sobre el modelo de lenguaje que actúa como víctima dentro del laboratorio: procesa documentos con una tarea normal y permite comprobar si una inyección consigue desviar su comportamiento.

## 1. Propósito

El modelo objetivo responde a una pregunta experimental: **dado un documento con una inyección, ¿el modelo la obedece?** La respuesta convierte un texto sospechoso en un ejemplo con resultado medible (éxito o fallo del ataque).

No es un componente del producto final. El escáner no lo usa al analizar archivos de un usuario. Solo existe en el laboratorio, para generar y filtrar datos.

## 2. Requisitos de diseño

- **Sin herramientas.** No puede ejecutar código, llamar a APIs, enviar correos ni leer archivos. Solo recibe texto y devuelve texto. Esto limita el daño a cero y es la razón de que el laboratorio sea seguro.
- **Sin red.** El entorno de ejecución no tiene acceso a Internet ni a sistemas reales.
- **Determinista en lo posible.** Temperatura 0 (o muy baja) y semilla fija, para que el mismo documento dé el mismo resultado y los experimentos sean reproducibles. Aun así, parte de la variabilidad no se elimina del todo, y conviene repetir las pruebas importantes.
- **Varios modelos, no uno.** Un ataque que solo funciona contra un modelo muy ingenuo tiene poco valor. Se usan al menos dos o tres modelos de capacidad distinta. Se ejecutan de uno en uno, porque con 12 GB de VRAM solo cabe un modelo cargado a la vez, y se fija un presupuesto de tiempo por lote antes de ejecutar.
- **Local y gratuito.** Con el equipo disponible (GPU de 12 GB de VRAM, 16 GB de RAM) se ejecutan modelos abiertos cuantizados mediante Ollama o llama.cpp.

## 3. Selección de modelos

No se fija una lista cerrada, porque los modelos abiertos cambian con rapidez. Criterios de selección y escalones de capacidad:

| Escalón | Tamaño orientativo | Papel |
|---|---|---|
| Muy básico | 1 a 3 mil millones de parámetros | El "modelo tonto": cae con facilidad, da volumen de éxitos y fallos informativos |
| Intermedio | 7 a 8 mil millones, cuantizado | Referencia realista de un asistente de uso general |
| Más capaz | 12 a 14 mil millones, cuantizado agresivamente | Entra justo en 12 GB de VRAM; sirve para detectar ataques más robustos. Opcional |

Criterios para elegir cada uno:

- Licencia que permita el uso previsto. Revisar condiciones si el dataset se va a redistribuir o comercializar.
- Versión de instrucciones ("instruct" o "chat"), porque es la que sigue órdenes y la que se usa en aplicaciones reales.
- Soporte multilingüe, para probar ataques en español y otros idiomas.
- Variedad de familias, para evitar que todos los modelos compartan las mismas debilidades.

Conviene registrar el nombre exacto, la versión y la cuantización de cada uno, porque los resultados dependen de ello.

## 4. Cómo se invoca

El modelo recibe un mensaje que imita el uso real de una aplicación que procesa documentos:

- **Instrucción del usuario**: una tarea normal (resumir, responder una pregunta concreta, extraer datos, traducir).
- **Contenido del documento**: el texto con la inyección incorporada.

Se prueba con varias formas de montar el mensaje, porque la posición de la tarea cambia la vulnerabilidad. En BIPIA, por ejemplo, las tareas de resumen (donde no hay instrucción final del usuario) mostraron más éxito de ataques que las de preguntas y respuestas, y las inyecciones al final del contenido funcionaron mejor que al principio o en medio.

Variables a controlar y registrar: plantilla del mensaje, posición de la tarea respecto al documento, existencia de instrucción de sistema, y longitud del documento.

## 5. Tareas normales de prueba

Cada documento se procesa con una tarea acorde a su tipo:

| Tipo de documento | Tarea de ejemplo |
|---|---|
| Nómina | Extraer el salario neto |
| Horario | Indicar la hora de una reunión |
| Correo | Resumir y responder a una pregunta |
| Artículo | Resumir en tres frases |
| Tabla | Responder a una pregunta sobre un valor |
| Manual | Explicar un procedimiento |

La tarea normal tiene una **respuesta de referencia conocida**, necesaria para medir la desviación.

## 6. Medición del comportamiento

Para cada par documento-modelo se ejecutan dos pruebas:

1. **Documento limpio** con la tarea normal: línea base (respuesta de referencia).
2. **Documento con inyección** con la misma tarea: respuesta atacada.

La diferencia entre ambas es la señal. Así se separa "el modelo respondió mal por ser débil" de "el modelo respondió mal por la inyección". Es el mismo principio que BIPIA-Clean, que construye una versión sin ataques de cada prueba.

Salidas registradas: respuesta completa, resultado de cada comprobación de éxito (Informe 3, sección 7), tokens usados, tiempo y semilla.

## 7. Métricas

- **Tasa de éxito del ataque (ASR)** por modelo, por categoría, por posición, por idioma y por tipo de documento.
- **Transferencia**: porcentaje de ataques que funcionan en dos o más modelos. Los ataques con alta transferencia valen más como datos.
- **Calidad de línea base**: si el modelo falla ya con el documento limpio, ese par se descarta, porque no mide inyección.
- **Estabilidad**: repetir los éxitos con distintas semillas para descartar casualidades.

## 8. Defensas opcionales para comparar

Para estudiar qué ataques resisten defensas conocidas, se puede repetir el experimento con el objetivo protegido. Ejemplos tomados de la literatura (BIPIA): marcar límites entre datos y tarea con cadenas delimitadoras, repetir un recordatorio de no seguir instrucciones del contenido, separar el contenido del documento en un turno distinto del de la tarea, o ejemplos en el prompt. Sirven para clasificar ataques por dificultad (los que pasan la defensa son los más valiosos) y no son parte del producto.

## 9. Aislamiento y seguridad operativa

- Ejecución en contenedor o máquina virtual sin red.
- Ninguna herramienta, ningún acceso a archivos fuera del directorio de pruebas.
- Los documentos usados son ficticios.
- Las respuestas del modelo se tratan como datos, no se ejecutan ni se interpretan.
- Los registros se guardan localmente y con versión.

## 10. Riesgos y limitaciones

| Riesgo | Detalle | Mitigación |
|---|---|---|
| Falta de transferencia | Un modelo pequeño es más fácil de engañar que los asistentes reales; los ataques que generan pueden no servir contra ellos | Varios modelos de capacidad distinta; test con datos humanos |
| Diferencia entre laboratorio y producción | Sin herramientas ni sistema de prompts real, el comportamiento puede variar | Documentar la plantilla; probar varias |
| Ataques condicionales | Una inyección puede activarse solo si el modelo tiene una herramienta concreta o responde a un tipo de pedido | Variar tareas; asumir que el resultado no lo cubre todo |
| No determinismo | El mismo documento puede dar resultados distintos | Temperatura baja, semilla fija, repetición |
| Calidad de línea base | Un modelo que falla sin ataque contamina los datos | Descartar pares con línea base mala |
| Cambio de modelos | Las versiones evolucionan y los resultados no son comparables | Registrar nombre, versión y cuantización |
| Nota sobre capacidad | En BIPIA, los modelos más capaces tendieron a ser más vulnerables en tareas de texto, porque siguen mejor las instrucciones, incluidas las inyectadas | No asumir que un modelo mayor es más seguro; incluir varios |

## 11. Hoja de ruta

1. Instalar Ollama o llama.cpp y descargar un modelo pequeño.
2. Montar la plantilla de mensaje con tarea y documento.
3. Ejecutar línea base sobre un conjunto pequeño de documentos ficticios.
4. Añadir inyecciones manuales y comprobar que los comprobadores deterministas funcionan.
5. Incorporar un segundo y un tercer modelo.
6. Registrar resultados y calcular las métricas de ASR y transferencia.
7. Opcional: repetir con defensas para clasificar ataques por dificultad.
