# Diseño de avac-gestion

Herramienta para que un docente diagnostique el diseño de su aula del AVAC (Moodle 4.5 de la UPS) con criterios base agrupados en cinco áreas, y reciba después recomendaciones de mejora. Funciona en la pestaña Code de Claude Desktop, Claude Code, la app de ChatGPT/Codex, Codex CLI y Gemini CLI.

## Principios

1. **Sin datos personales.** La herramienta lee la configuración y el contenido del aula como docente. Nunca abre páginas que listan estudiantes, entregas, calificaciones individuales, mensajes de foro ni registros. Tampoco incluye calificaciones.
2. **Lo determinista en código y el juicio en la IA.** Los criterios que se pueden contar (por ejemplo, actividades con finalización) se evalúan en Python. La IA evalúa solo los criterios de juicio (por ejemplo, si un logro es observable) y siempre cita la evidencia.
3. **El docente inicia sesión.** La herramienta abre un navegador y el docente entra con su cuenta. Nunca se escriben contraseñas.
4. **Solo lectura.** La herramienta no cambia nada en el AVAC. Las recomendaciones las aplica el docente.
5. **Una sola fuente de criterios:** `criterios/criterios.yaml` (ver «Fundamento»), con cada criterio en un área temática. El docente puede agregar criterios de juicio propios y desactivar criterios base con un Markdown sencillo, `mis-criterios.md`; ese archivo solo dice qué revisar y no cambia las reglas de privacidad ni de las skills.

## Piezas

```
avac-gestion/
├─ .claude-plugin/plugin.json, marketplace.json   Claude Code (Codex también lee marketplace.json)
├─ .codex-plugin/plugin.json                      Codex
├─ gemini-extension.json + GEMINI.md               Gemini CLI
├─ INSTALAR.md                                     Instrucciones de instalación que sigue la IA
├─ skills/diagnosticar-aula/SKILL.md              Paso 1
├─ skills/recomendar-mejoras/SKILL.md             Paso 2
├─ criterios/criterios.yaml                       Criterios base (id, área, tipo, nivel, cómo verificar)
├─ src/avac_diag/                                 CLI de Python «avac-diag»
└─ tests/                                         Pruebas con HTML de ejemplo (sin red)
```

El CLI se instala una vez con `uv tool install` desde el ZIP de GitHub (sin git) y queda en `~/.local/bin`. Así todos los agentes lo llaman igual. Las skills verifican primero `avac-diag --version` y, si no está en el PATH de la sesión, usan la ruta completa; si no existe, siguen `INSTALAR.md`.

En la app de escritorio no hay forma documentada de agregar un marketplace de GitHub, así que la instalación por defecto copia las skills en la carpeta personal de cada agente (`avac-diag instalar-skills`: `~/.claude/skills/` y `~/.agents/skills/`). Por eso el paquete incluye las skills y los criterios (`hatch_build.py`). Quien usa la terminal puede instalar el plugin desde el marketplace.

## CLI avac-diag

| Comando | Qué hace | Salida |
|---|---|---|
| `avac-diag verificar` | Python, navegador de Playwright, sesiones guardadas | texto |
| `avac-diag login <url-instancia>` | Abre Chromium visible; el docente entra; se guarda el estado | `~/.avac-gestion/sesiones/<host>_<ruta>.json` (0600) |
| `avac-diag leer <url-curso> [--salida DIR] [--sin-plan]` | Lee el aula en modo headless con la sesión guardada y descarga el plan analítico del aula | `DIR/aula.json`, `DIR/plan_analitico.<ext>` |
| `avac-diag ra [archivo.pdf\|.docx\|.txt\|.md] [--salida DIR]` | Extrae los resultados de aprendizaje; sin archivo, usa el plan analítico que descargó `leer` en `DIR` | `DIR/ra.json` |
| `avac-diag evaluar DIR [--mis-criterios RUTA]` | Aplica los criterios automáticos de `criterios.yaml` a `aula.json` (+`ra.json`); agrega los criterios propios del docente y quita los de «No usar» | `DIR/evaluacion.json`, `DIR/juicio/<id>.json` (cada uno de unos 12 000 caracteres como máximo: los textos largos se recortan y el extracto se marca con `_recortado`), `DIR/juicio/alineamiento.json` (RA, unidades del programa y cada actividad calificable con su consigna) |
| `avac-diag informe DIR` | Genera el informe del docente a partir de `diagnostico.json`, que escribe la IA | `DIR/diagnostico.md`, `DIR/diagnostico.html` |
| `avac-diag plantilla-criterios [RUTA] [--forzar]` | Escribe una plantilla comentada de `mis-criterios.md` | `~/.avac-gestion/mis-criterios.md` (0600) |
| `avac-diag instalar-skills` / `desinstalar-skills` | Copia o quita las skills en la carpeta personal de Claude y de Codex; solo toca las carpetas que creó (marca `.avac-diag-instalado`) | `~/.claude/skills/<skill>/`, `~/.agents/skills/<skill>/` |

Variables de entorno: `AVAC_DIAG_SESION` (ruta de un storageState a usar en lugar del guardado), `AVAC_DIAG_HOME` (por defecto `~/.avac-gestion`) y `AVAC_DIAG_MIS_CRITERIOS` (ruta de `mis-criterios.md`).

### Páginas permitidas (lista blanca)

La lectura pasa por una única función `abrir(url)`. Esa función rechaza cualquier ruta fuera de esta lista:

- `course/view.php` (solo `#region-main`, sin bloques laterales)
- `course/edit.php` (ajustes del curso: formato, finalización habilitada)
- `course/modedit.php?update=` (ajustes de cada actividad o recurso)
- `course/completion.php` (condiciones de finalización del curso)
- `grade/edit/tree/index.php` (configuración del libro: categorías y pesos, sin calificaciones)
- `grade/grading/manage.php` (definición de rúbricas y guías)
- `question/edit.php`, `question/banks.php` y `question/edit.php?courseid=` (categorías del banco y cantidades)
- `mod/quiz/edit.php` (preguntas del cuestionario: tipos y puntos)
- `mod/lesson/edit.php` (páginas de la lección)
- `lib/ajax/service.php` con `core_courseformat_get_state` (estructura en JSON)
- `lib/ajax/service.php?info=block_academicdocs_get_program` (POST), solo con el nombre corto del curso y el correo que la página del curso entrega a su bloque «Documentos Académicos» (para descargar el programa analítico)
- `mod/resource/view.php?id=<cmid>&redirect=1` (solo recursos de tipo archivo del curso) y el `pluginfile.php/<contexto>/mod_resource/content/…` al que redirige, solo si el contexto es el de un recurso del curso (para descargar el plan analítico)

Están siempre prohibidas: `user/`, `report/`, `grade/report/`, `mod/*/report.php`, `mod/assign/view.php?action=grading`, `mod/forum/view.php`, `mod/forum/discuss.php`, `message/` y `enrol/`. Además, toda salida pasa por un filtro que elimina correos electrónicos y cédulas (10 dígitos).

### Contrato de aula.json

```json
{
  "version": 1,
  "leido": "2026-12-17T10:00:00-05:00",
  "instancia": "https://avac.ups.edu.ec/posgrado2025",
  "curso": {"id": 982, "nombre": "...", "formato": "topics", "finalizacion_habilitada": true},
  "secciones": [
    {"numero": 0, "nombre": "General", "visible": true, "resumen_html": "...", "resumen_texto": "...",
     "restriccion": null,
     "modulos": [
       {"cmid": 33186, "tipo": "label", "nombre": "...", "visible": true,
        "descripcion_html": "...", "descripcion_texto": "...",
        "finalizacion": {"modo": 0|1|2, "condiciones": ["view", "grade", "submit", "posts:2", ...]},
        "restriccion": {"json": "...", "texto": "..."},
        "calificacion": {"maxima": 10, "metodo": "simple|rubric|guide", "categoria": "..."},
        "ajustes": { "...campos relevantes del formulario de edición..." },
        "rubrica": {"criterios": [{"descripcion": "...", "niveles": [{"definicion": "...", "puntos": 3}]}]},
        "cuestionario": {"preguntas": [{"tipo": "multichoice", "puntos": 1}], "revision": {...}, "retro_global": [...]}
       }
     ]}
  ],
  "libro": {"categorias": [{"nombre": "...", "peso": 40, "agregacion": "..."}]},
  "banco": {"categorias": [{"nombre": "...", "preguntas": 12}]},
  "plan_analitico": {"estado": "descargado|sin_ra|formato_no_admitido|no_descargable|no_encontrado",
                     "archivo": "plan_analitico.pdf", "contiene_titulo_ra": true,
                     "modulo": {"cmid": 33190, "nombre": "Plan analítico", "seccion": 0, "tipo": "resource"},
                     "candidatos": [{"cmid": 33190, "tipo": "resource", "nombre": "...", "seccion": 0, "puntaje": 10}],
                     "avisos": ["candidatos revisados o que no se pudieron descargar"]},
  "avisos": ["páginas que no se pudieron leer y por qué"]
}
```

### Contrato de evaluacion.json

```json
{
  "version": 1,
  "curso": {"id": 982, "nombre": "..."},
  "resultados": [
    {"id": "S1-03", "nombre": "...", "area": 1, "area_nombre": "Diseño del aula", "nivel": "esencial|recomendado", "tipo": "automatico",
     "estado": "cumple|parcial|no_cumple|no_aplica|no_verificable", "evidencia": ["Sección 2: sin resumen", "..."]}
  ],
  "pendientes_juicio": [
    {"id": "S1-05", "nombre": "...", "pregunta": "...", "extracto": {"...partes de aula.json necesarias..."}}
  ],
  "alineamiento": {"ra": ["RA1 ...", "..."], "actividades_calificables": [{"cmid": 1, "nombre": "...", "tipo": "assign"}]},
  "criterios_propios": {"archivo": "mis-criterios.md", "cantidad": 1},
  "desactivados": [{"id": "S4-07", "nombre": "Lección ramificada"}]
}
```

Cada resultado y pendiente lleva `origen`: `base` (de `criterios.yaml`) o `propio` (de `mis-criterios.md`, ids `P-01`, `P-02`…, `area_nombre` «Criterios propios del docente»).

`no_verificable`: el criterio no se pudo comprobar automáticamente porque la página que necesita no se pudo leer o cambió de formato (evidencia «No se pudo leer…»). No es un incumplimiento: el informe pide revisarlo a mano. `no_aplica` queda para lo que no hay que medir.

La evidencia automática usa los nombres del AVAC, no los internos de Moodle: «Tarea», «Cuestionario», «rúbrica», «guía de evaluación» (la tabla está en `src/avac_diag/vocabulario.py`).

### Informe del docente

La IA resuelve los criterios de juicio y escribe solo `diagnostico.json` (con hasta cinco `hallazgos` en lenguaje claro). `avac-diag informe` lo convierte en `diagnostico.md` y `diagnostico.html` (autocontenido y listo para imprimir en A4; desde el navegador se guarda como PDF). Así el informe tiene el mismo formato con Claude, Codex o Gemini, y la evidencia larga se resume igual en todos: el conteo, el motivo y como máximo tres ejemplos («y 34 más»); la lista completa queda en `diagnostico.json`. Orden: resumen por área, hallazgos prioritarios, resultados por área (de lo más grave a lo cumplido; esenciales antes que recomendados), alineamiento con los RA, lista para revisar a mano y privacidad. Antes de escribir, todo texto pasa por el filtro de privacidad.

## Skills

- **diagnosticar-aula:** `verificar` → `login` (si hace falta) → `leer` (descarga el plan analítico) → `ra` (sin archivo; pide el plan al docente solo si el aula no lo tiene o no trae RA) → ofrece criterios propios (la IA escribe `mis-criterios.md` con lo que el docente describe y se lo muestra) → `evaluar` → la IA resuelve `pendientes_juicio` y arma la matriz RA × actividades. Escribe `diagnostico.json` en `diagnostico-aula-<id>/` y ejecuta `avac-diag informe`, que genera `diagnostico.md` y `diagnostico.html`.
- **recomendar-mejoras:** lee `diagnostico.json` y escribe `recomendaciones.md`. Prioriza lo esencial. Cada recomendación dice qué cambiar, por qué (criterio y RA), dónde en el AVAC y a qué área de los lineamientos pertenece (o «criterio propio del docente»). Cuando corresponde, propone un texto listo para pegar. No aplica cambios.

## Ciclo de mejora

1. Diagnóstico inicial.
2. Recomendaciones.
3. El docente aplica los cambios.
4. Diagnóstico final y comparación con el inicial.

## Fundamento

Los criterios base se apoyan en los lineamientos del curso «Uso avanzado del AVAC con IA para la gestión académica» de la UPS. Se agrupan en cinco áreas (claves de `areas` en `criterios.yaml`): 1 Diseño del aula; 2 Interacción y colaboración; 3 Tareas, rúbricas y retroalimentación; 4 Cuestionarios, banco de preguntas y lección; 5 Libro de calificaciones y seguimiento. Los códigos de criterio (`S1-01`…`S5-04`) conservan el número del área.

## Notas de implementación

- **Lista blanca.** Además de las rutas de arriba, se permiten `question/bank/managecategories/category.php?courseid=` (categorías del banco, si `question/edit.php` no las muestra) y `report/outline/index.php?id=<curso>` (Actividad del curso: vistas agregadas, sin nombres). Cualquier otra ruta bajo `report/` sigue prohibida. También se prohíbe todo `mod/assign/view.php`.
- **Atadura al curso.** La guardia exige que `id`/`courseid` sea el curso indicado, que `update`/`cmid` sea un módulo de ese curso (según `core_courseformat_get_state`) y que `contextid` sea el de un módulo ya leído. Cada ruta tiene su lista cerrada de parámetros, y ninguna lectura lleva `sesskey`. Las redirecciones también pasan por la guardia. Un recurso solo se descarga si el campo oculto `course` de su `modedit.php` es el curso indicado. En la estructura de respaldo (sin AJAX), los `li.activity` dentro de resúmenes o descripciones se ignoran.
- **Lectura sin navegador.** `leer` usa el cliente HTTP de Playwright con el storageState; Chromium solo hace falta para `login`.
- **Restricciones de sección.** Sin `course/editsection.php`, la restricción de una sección solo trae el texto visible en la página del curso (`json: null`).
- **Libro.** La agregación y la calificación máxima de cada categoría se leen de `grade/edit/tree/index.php` (columna «Estado» y `data-grademax`); no hace falta `grade/edit/tree/category.php`.
- **Tipo de módulo.** `tipo` es el nombre del plugin (`forum`); el nombre visible va en `tipo_nombre`.
- **Finalización bloqueada.** Cuando hay estudiantes que completaron la actividad, Moodle bloquea la finalización y la envía en campos ocultos; se leen esos campos.
- **Banco.** Cada categoría lleva su contexto; los criterios cuentan solo las del curso.
- **Filtro de privacidad.** Se conservan los números de 10 dígitos que son fechas de restricciones dentro del JSON de disponibilidad (`"t":…`).
- **Extractos.** Una ruta de módulos puede filtrar por tipo: `modulos[forum,workshop].ajustes`, para no enviar a la IA los ajustes de todos los módulos.
- **evaluacion.json.** `alineamiento` une los campos del YAML (`descripcion`, `salida`, `referencia`) con `ra` y `actividades_calificables`.
- **Plan analítico.** Primero, el bloque «Documentos Académicos» de la página del curso: `leer` toma de esa página el nombre corto del curso y el correo con los que el bloque llama a su servicio `block_academicdocs_get_program` (`lib/ajax/service.php`, POST con la clave de sesión) y recibe el PDF oficial del programa. La guardia solo permite ese método con esos dos argumentos exactos, leídos de la página de este curso; el correo no se guarda en ningún archivo. Si el aula no tiene el bloque o su programa no trae «Resultados de aprendizaje», `leer` busca candidatos por el nombre del módulo: «plan/programa analítico» (10), «sílabo/syllabus» (9), «plan/programa de la asignatura» (8), «plan docente/de curso» (6), «planificación» (4) y, con 1, los demás archivos de la sección General. Descarga hasta 3 recursos de tipo archivo (`resource`), del mejor al peor, y elige el primero que tenga el título «Resultados de aprendizaje». Con puntaje menor que 8, un archivo sin ese título se descarta (por ejemplo, una «Planificación de actividades» en Excel). Los enlaces (`url`), carpetas (`folder`) y páginas (`page`) con esos nombres se listan como candidatos, pero no se descargan. El contexto del recurso sale de su `modedit.php`; la descarga usa `mod/resource/view.php?redirect=1` y solo sigue la redirección a `pluginfile.php` de ese mismo contexto y del área `mod_resource/content`. Abrir el recurso registra en Moodle una vista del docente (y, si la tiene, su finalización); no cambia nada del aula.
- **Criterios propios.** `mis_criterios.py` lee `mis-criterios.md` como texto (sin interpretar HTML ni Markdown) y produce criterios con la misma forma que los del YAML; `Dónde` es una lista cerrada que elige rutas de extracto ya existentes, así el docente no escribe rutas. Formato, límites y tabla de `Dónde`: docs/CLI.md.
- **Formatos de RA.** `ra` lee PDF (pdfplumber), .docx (texto de párrafos y tablas), .txt y .md. Quita los pies de página de los PDF de la UPS («Página 1 de 4», fecha y hora, «público») y corta la sección en el siguiente título, aunque esté numerado («4. Contenidos»).
