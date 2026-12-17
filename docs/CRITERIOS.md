# Criterios del diagnóstico del aula

47 criterios base, en cinco áreas (fundamento: [DISENO.md](DISENO.md#fundamento)). **Tipo:** «Automático» lo comprueba la herramienta contando en la configuración; «IA» lo juzga la IA citando la evidencia del aula. **Nivel:** E = esencial, R = recomendado.

## Área 1 · Diseño del aula (19)

| Id | Criterio | Nivel | Tipo | Qué se comprueba | Dónde en el AVAC |
|---|---|---|---|---|---|
| S1-01 | Seguimiento de finalización habilitado | E | Automático | «Habilitar seguimiento de finalización» = Sí | Configuración del curso › Finalización |
| S1-02 | Condiciones de finalización visibles y secciones ocultas invisibles | R | IA | «Mostrar condiciones de finalización de actividad» = Sí y secciones ocultas «totalmente invisibles» | Configuración del curso |
| S1-03 | Formato y fechas del curso | R | IA | Formato por temas o secciones personalizadas, una sección por unidad; fechas de inicio y fin del periodo | Configuración del curso |
| S1-04 | Presentación del docente y bienvenida | E | IA | Área de texto con foto, nombre, correo institucional, breve reseña y bienvenida | Sección General |
| S1-05 | Guía del curso | E | IA | Una Página con resultados de aprendizaje, unidades y plan de evaluación (componentes, puntos, total 100, aprobación 70) | Sección General › Página |
| S1-06 | Foro de presentación | R | IA | Foro de presentación de tipo «Cada persona plantea un tema» con descripción visible | Sección General › Foro |
| S1-07 | Canales de comunicación | E | IA | Avisos con suscripción forzosa; foro de consultas cuya descripción indica el tiempo de respuesta | Sección General › Avisos y foro de consultas |
| S1-08 | Calendario de sesiones y enlace a la clase | R | IA | Tabla de sesiones en vivo y un recurso URL cuyo nombre dice a dónde lleva, en ventana emergente | Sección General |
| S1-09 | Recuadro de cada unidad | E | Automático | El resumen incluye descripción de la unidad, logros de aprendizaje y contenido | Resumen de cada sección de unidad |
| S1-10 | Logros observables y tomados del programa | E | IA | Los logros usan verbos observables y corresponden a los resultados de aprendizaje del programa analítico | Resumen de cada sección de unidad |
| S1-11 | Recursos y actividades separados | E | IA | Encabezados «Recursos de aprendizaje» y «Actividades de aprendizaje» (Áreas de texto) | Cada sección de unidad |
| S1-12 | «Para qué» y tiempo estimado en cada elemento | E | Automático | La descripción incluye «Para qué» y el tiempo estimado | Descripción de cada recurso y actividad (con «Muestra la descripción en la página del curso») |
| S1-13 | Al menos una actividad por unidad | E | IA | Cada unidad tiene al menos una Tarea, Foro, Cuestionario, Taller o Lección | Página del curso |
| S1-14 | Finalización en cada recurso y actividad | E | Automático | Condición distinta de «Nada» (las Áreas de texto quedan sin finalización) | Ajustes de cada elemento › Condiciones de finalización |
| S1-15 | Ruta encadenada con restricciones | E | Automático | Las actividades se habilitan al completar la anterior, con la condición visible | Ajustes de cada actividad › Restricciones de acceso |
| S1-16 | Unidad siguiente restringida | E | IA | Cada unidad a partir de la segunda se habilita por finalización de la anterior o por fecha | Ajustes de la sección › Restricciones de acceso |
| S1-17 | Plan de evaluación completo | E | IA | Tabla con componentes, puntos, actividades por componente, total 100 y aprobación 70 | Guía del curso |
| S1-18 | Accesibilidad del contenido | E | IA | Encabezados reales (h4/h5), texto alternativo en imágenes, enlaces descriptivos (no «clic aquí»), tablas con fila de encabezado | HTML de resúmenes, descripciones y páginas |
| S1-19 | Archivos y enlaces bien presentados | R | IA | Nombre con tipo y tema; un archivo por recurso; Carpeta para varios; Archivo incrustado; URL en ventana emergente | Ajustes de Archivo y URL › Apariencia |

## Área 2 · Interacción y colaboración (10)

| Id | Criterio | Nivel | Tipo | Qué se comprueba | Dónde en el AVAC |
|---|---|---|---|---|---|
| S2-01 | Consigna completa en foros y Taller | E | IA | Para qué y tiempo; qué publicar y extensión; regla de interacción; dos plazos; criterio de calificación | Descripción del foro o Taller |
| S2-02 | Tipo de foro según el propósito | E | IA | P y R, Debate sencillo, Cada persona plantea un tema, Blog o General según la consigna | Ajustes del foro › Tipo de foro |
| S2-03 | Foro calificado con rúbrica | E | Automático | Tipo Puntuación y método Rúbrica o Guía | Ajustes del foro › Calificación del foro completo |
| S2-04 | Plazos y sin doble calificación en el foro | E | IA | Fecha de entrega y fecha límite; «Tipo de consolidación» = No hay valoraciones cuando se califica el foro completo | Ajustes del foro › Disponibilidad y Calificaciones |
| S2-05 | Finalización del foro por participación | E | IA | Finalización por publicaciones, temas o respuestas (por ejemplo, un tema y dos respuestas) | Ajustes del foro › Condiciones de finalización |
| S2-06 | Suscripción adecuada | R | IA | Avisos forzosa; foro calificable automática; foro de consultas opcional | Ajustes del foro › Suscripción |
| S2-07 | Aporte propio y política de IA en la consigna | E | IA | Pide un caso, contexto o evidencia propia y declara el nivel de uso de IA permitido con un modelo de declaración | Descripción de foros, Taller y Tareas |
| S2-08 | Taller entre pares | R | Automático | Hay al menos un Taller | Página del curso |
| S2-09 | Configuración del Taller | R | IA | Estrategia Rúbrica; Envío 80 y Evaluación 20 con categoría; instrucciones de envío y de evaluación; fechas de cada fase y cambio automático; 2 o 3 evaluaciones; ejemplos y retroalimentación global | Ajustes del Taller |
| S2-10 | Modo de grupo coherente | R | IA | Modo de grupo activado cuando la consigna es grupal | Ajustes comunes del módulo |

## Área 3 · Tareas, rúbricas y retroalimentación (6)

| Id | Criterio | Nivel | Tipo | Qué se comprueba | Dónde en el AVAC |
|---|---|---|---|---|---|
| S3-01 | Consigna completa de la tarea | E | IA | Para qué, pasos numerados, qué entregar (formato y extensión), criterios, aporte propio y uso de IA permitido | Tarea › Descripción |
| S3-02 | Entrega con formato y fechas | E | IA | Tipos de entrega con número y tipo de archivos; permitir entregas desde, fecha de entrega, fecha límite y recordatorio para calificar | Tarea › Tipos de entrega y Disponibilidad |
| S3-03 | Tarea con método avanzado | E | Automático | Rúbrica o Guía de evaluación | Tarea › Calificación › Método de calificación |
| S3-04 | Calidad de la rúbrica | E | IA | «Listo para su uso»; 3 a 5 criterios; 4 niveles; cada nivel describe algo visible en el trabajo; visible antes de entregar | Calificación avanzada |
| S3-05 | Retroalimentación habilitada | E | IA | Comentarios de retroalimentación activos (y Anotar PDF si se entrega PDF) | Tarea › Tipos de retroalimentación |
| S3-06 | Entrega por grupo y flujo de calificación | R | IA | Entrega por grupo en trabajos de equipo; workflow de calificaciones cuando hay varios evaluadores | Tarea › Configuración de entrega por grupo y Calificación |

## Área 4 · Cuestionarios, banco de preguntas y lección (8)

| Id | Criterio | Nivel | Tipo | Qué se comprueba | Dónde en el AVAC |
|---|---|---|---|---|---|
| S4-01 | Banco organizado por categorías | E | Automático | Al menos dos categorías propias (una por unidad o tema), no todo en «Por defecto» | Banco de preguntas › Categorías |
| S4-02 | Variedad y cantidad de preguntas | E | IA | 15 o más preguntas de 3 o más tipos | Banco de preguntas |
| S4-03 | Cuestionario con retroalimentación global | E | Automático | Mensajes por rango de calificación que dicen qué hacer después | Cuestionario › Retroalimentación global |
| S4-04 | Preguntas aleatorias | E | IA | Usa preguntas aleatorias de una categoría | Cuestionario › Preguntas |
| S4-05 | Ajustes según el uso del cuestionario | E | IA | Comportamiento, intentos, tiempo, opciones de revisión y calificación máxima coherentes con Diagnóstico (máx. 0), Práctica o Evaluación (peso de la unidad) | Ajustes del cuestionario |
| S4-06 | Seguridad de la evaluación | R | IA | En evaluaciones sumativas: preguntas y respuestas aleatorias; contraseña o Safe Exam Browser si es presencial | Cuestionario › Restricciones extra |
| S4-07 | Lección ramificada | R | IA | Al menos dos decisiones que llevan a páginas distintas y una página de error que regresa a la decisión | Lección › Editar |
| S4-08 | Retroalimentación por pregunta | E | IA | Retroalimentación general y por opción; información para evaluadores en ensayos | Formulario de cada pregunta |

## Área 5 · Libro de calificaciones y seguimiento (4)

| Id | Criterio | Nivel | Tipo | Qué se comprueba | Dónde en el AVAC |
|---|---|---|---|---|---|
| S5-01 | Libro con una categoría por componente | E | Automático | Al menos dos categorías que corresponden a los componentes del plan | Calificaciones › Configuración Calificaciones |
| S5-02 | Libro alineado con el plan de evaluación | E | IA | Cálculo total adecuado (Suma o Media ponderada); pesos iguales al plan; total del curso 100; nada fuera de categoría sumando; aprobación 70 | Calificaciones › Configuración Calificaciones |
| S5-03 | Cada actividad calificable en su categoría | E | IA | Foros, Tareas, Talleres y Cuestionarios calificables tienen categoría de calificaciones | Ajustes de cada actividad › Calificación › Categoría |
| S5-04 | Recursos que nadie abre | R | IA | Recursos y actividades con pocas o ninguna vista | Informes › Actividad del curso (cifras agregadas, sin nombres) |

## Alineamiento con los resultados de aprendizaje

Cada resultado de aprendizaje (RA) del programa analítico debe tener al menos una actividad que lo evalúe, y cada actividad calificable debe responder a un RA, con un tipo de actividad acorde al verbo del RA: analizar → caso con rúbrica; aplicar → informe; argumentar → ensayo; crear → proyecto con guía de evaluación; reflexionar → diario con guía. Los logros de la unidad se copian del programa, no se inventan.

**Salida:** Tabla «resultado de aprendizaje → actividades que lo evalúan → peso en el libro» y lista de problemas: RA sin actividad, actividades sin RA, pesos distintos del plan.

## Reglas de redacción que se revisan

- «Un estudiante», nunca «su estudiante».
- «Calificación», nunca «nota».
- Sin fechas fijas en textos reutilizables: «hasta la fecha indicada en el aula».
- Enlaces que dicen a dónde llevan; nunca «clic aquí».
- Nombres exactos del AVAC (por ejemplo, «Calificación avanzada»).
- Trato de «usted» al estudiante.
