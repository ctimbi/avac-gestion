# avac-gestion

Diagnóstico del aula del AVAC con inteligencia artificial, según lo aprendido en el curso **«Uso avanzado del AVAC con IA para la gestión académica»**.

Funciona con **Claude Code**, **Codex** y **Gemini CLI**. Tiene dos pasos:

1. **Diagnosticar el aula** (`diagnosticar-aula`). Revisa la estructura, las consignas, la finalización, las rúbricas, los cuestionarios y el libro de calificaciones. Los contrasta con los criterios del curso y con los resultados de aprendizaje del programa analítico.
2. **Recomendar mejoras** (`recomendar-mejoras`). Propone cambios priorizados, dice dónde hacerlos en el AVAC y en qué sesión del curso se aprendieron, y ofrece textos listos para pegar. También compara un diagnóstico inicial con uno final.

## Qué hace y qué no hace

- **Lee solo el diseño del aula**, como docente:
  - la página del curso;
  - los ajustes de cada actividad;
  - las rúbricas;
  - el banco de preguntas;
  - la configuración del libro de calificaciones;
  - las cifras agregadas de «Actividad del curso»;
  - el plan analítico publicado en el aula (un archivo con un nombre como «Plan analítico», «Programa analítico» o «Sílabo»), del que toma los resultados de aprendizaje.
- **No lee datos de estudiantes:** ni participantes, ni entregas, ni calificaciones, ni mensajes de foro, ni registros. Esas páginas están bloqueadas en el código.
- **No cambia nada en el AVAC.** Usted aplica las mejoras.
- **No usa contraseñas.** Usted inicia sesión en una ventana del navegador.

Puede diagnosticar su aula de práctica de CourseLab o un aula suya de un periodo anterior. En ambos casos solo se lee el diseño.

## Instalación

Necesita Python 3.11 o superior y una de las tres herramientas: Claude Code, Codex o Gemini CLI.

### 1. La herramienta de lectura (una sola vez)

Con [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/ctimbi/avac-gestion
avac-diag instalar-navegador
avac-diag verificar
```

O con pipx:

```bash
pipx install git+https://github.com/ctimbi/avac-gestion
avac-diag instalar-navegador
```

**Con las versiones probadas (opcional).** `uv tool install` y `pipx` no leen `uv.lock`: instalan la versión más reciente de cada dependencia dentro de los rangos de `pyproject.toml`. Si prefiere exactamente las versiones con las que se probó la herramienta (las de `uv.lock`), clone el repositorio y use esas versiones como restricciones:

```bash
git clone https://github.com/ctimbi/avac-gestion
cd avac-gestion
uv export --frozen --no-dev --no-emit-project --no-hashes --format requirements.txt -o restricciones.txt
uv tool install . --constraints restricciones.txt
avac-diag instalar-navegador
```

### 2. Las skills en su herramienta de IA

**Claude Code**

```bash
claude plugin marketplace add https://github.com/ctimbi/avac-gestion
claude plugin install avac-gestion@avac-ups
```

**Codex**

```bash
codex plugin marketplace add https://github.com/ctimbi/avac-gestion
codex plugin add avac-gestion@avac-ups
```

**Gemini CLI**

```bash
gemini extensions install https://github.com/ctimbi/avac-gestion
```

## Uso

Abra su herramienta de IA en una carpeta de trabajo y escriba:

> Diagnostica mi aula del AVAC: https://avac.ups.edu.ec/courselab/course/view.php?id=123

La IA abrirá una ventana para que inicie sesión y buscará el plan analítico en el aula para tomar de ahí los resultados de aprendizaje. Solo si el aula no lo tiene, le pedirá el PDF o el texto. Al final encontrará `diagnostico-aula-123/diagnostico.md`. Cada criterio sale como cumple, parcial, no cumple, no aplica o **no verificable**: este último significa que la herramienta no pudo comprobarlo automáticamente (por ejemplo, una página del aula no se pudo leer). No es un incumplimiento; el informe le dice dónde revisarlo a mano.

### La sesión

`avac-diag login <instancia>` guarda solo las cookies del AVAC (no las de la cuenta de Microsoft) en `~/.avac-gestion/sesiones/`, con permisos solo para usted. Cuando la sesión vence, la herramienta se detiene y le pide iniciar sesión de nuevo con `avac-diag login <instancia>`. Al terminar, puede borrar la sesión guardada:

```bash
avac-diag logout https://avac.ups.edu.ec/courselab   # o: avac-diag logout --todas
```

Después:

> Recomiéndame mejoras para mi aula

Cuando aplique los cambios, vuelva a diagnosticar y pida:

> Compara mi diagnóstico inicial con el final

## Sus propios criterios

El diagnóstico usa los criterios del curso. Usted puede **agregar criterios suyos** y **dejar de usar** criterios del curso que no aplican a su aula, con un archivo de texto sencillo, `mis-criterios.md`.

La forma más fácil: cuando la IA se lo ofrezca antes de evaluar, descríbale con sus palabras qué quiere revisar. La IA escribe el archivo, se lo muestra y lo usa cuando usted lo confirma.

Si prefiere escribirlo usted, pida una plantilla:

```bash
avac-diag plantilla-criterios
```

La plantilla queda en `~/.avac-gestion/mis-criterios.md` y el diagnóstico la usa siempre que exista. Se ve así:

```markdown
## Cada unidad tiene un video de bienvenida
- Nivel: recomendado
- Dónde: Secciones
- Qué comprobar: al inicio de cada unidad hay un video corto del docente
- Pregunta: ¿Cada unidad empieza con un video de bienvenida?

## No usar
- S2-05
- S4-07
```

- Cada título `##` es un criterio. **Nivel** es `esencial` o `recomendado`.
- **Dónde** es la parte del aula que se revisa: Configuración del curso, Secciones, Recursos, Tareas, Foros, Talleres, Cuestionarios, Banco de preguntas, Lecciones, Libro de calificaciones, Actividad del curso o Toda el aula.
- **No usar** lista los códigos de los criterios del curso que no quiere usar.
- Si algo falta, la herramienta le dice en qué línea y qué corregir.

Sus criterios solo dicen **qué revisar**. No cambian las reglas: nunca se leen datos de estudiantes.

## Proyecto final del curso

1. Diagnóstico inicial de su aula.
2. Recomendaciones.
3. Aplique los cambios en el AVAC.
4. Diagnóstico final y comparación.
5. Entregue `diagnostico.md` (inicial y final), `recomendaciones.md`, `comparacion.md` y las capturas que pida la consigna.

## Para quien mantiene el repositorio

- Los criterios están en `criterios/criterios.yaml`. Cada criterio cita su sesión. Si el curso cambia, actualice primero este archivo. Los criterios propios del docente (`mis-criterios.md`) se describen en `docs/CLI.md`.
- El diseño y los contratos de datos están en `docs/DISENO.md`; el CLI, en `docs/CLI.md`.
- Las skills (`skills/*/SKILL.md`) son las mismas para Claude Code, Codex y Gemini CLI. Cada herramienta tiene su manifiesto: `.claude-plugin/`, `.codex-plugin/` y `gemini-extension.json`.
- La versión se cambia solo en `src/avac_diag/__init__.py` y se copia en los tres manifiestos; `tests/test_version.py` avisa si no coinciden.
