# avac-gestion

Una herramienta para que el docente de la UPS revise el **diseño de su aula del AVAC** con ayuda de la inteligencia artificial y reciba sugerencias concretas para mejorarla. Revisa la estructura, las consignas, la finalización, las rúbricas, los cuestionarios y el libro de calificaciones, y los contrasta con los resultados de aprendizaje del programa analítico. Al final usted tiene un informe que se abre en el navegador (`diagnostico.html`, también en Markdown) y, si lo pide, un plan de mejoras con textos listos para pegar.

**Lo que nunca hace:**

- **No lee datos de estudiantes:** ni participantes, ni entregas, ni calificaciones, ni mensajes de foro, ni registros. Esas páginas están bloqueadas en el código.
- **No cambia nada en su aula.** Usted decide y aplica las mejoras.
- **No pide su contraseña.** Usted inicia sesión en una ventana del navegador.

## Instalación (5 minutos)

1. **Instale la app de escritorio de Claude** ([claude.ai/download](https://claude.ai/download)), o la app de ChatGPT con Codex.
2. **Abra la pestaña Code** (en ChatGPT, Codex) y elija o cree una carpeta para sus diagnósticos, por ejemplo «Diagnóstico AVAC».
3. **Pegue este mensaje** y acepte los permisos que le pida:

   > Instala la herramienta avac-gestion siguiendo las instrucciones de https://github.com/ctimbi/avac-gestion/blob/main/INSTALAR.md

   La IA instala lo necesario (le pedirá su visto bueno antes de instalar `uv`, un instalador de programas) y le avisa cuando termina.
4. **Cierre la app por completo y vuelva a abrirla** (en Mac, Cmd+Q; en Windows, también desde el ícono junto al reloj).

> El chat normal de Claude (claude.ai o la app sin la pestaña Code) **no puede** usar la herramienta: necesita la pestaña Code, que ejecuta programas en su equipo.

## Uso

En la pestaña Code de Claude (o en Codex), en su carpeta de diagnósticos, escriba:

> Diagnostica mi aula: https://avac.ups.edu.ec/posgrado2025/course/view.php?id=123

1. Se abre una ventana nueva del navegador, «Google Chrome for Testing»: **inicie sesión ahí** con su cuenta institucional (no en su navegador habitual). La herramienta continúa sola.
2. La IA descarga el plan analítico del aula (del bloque «Documentos Académicos» o de un archivo publicado) y toma los resultados de aprendizaje, y los contenidos y logros de cada unidad. Solo si no lo encuentra, le pide el PDF o el texto.
3. Revisa si cada actividad calificable corresponde a los contenidos, al logro y al resultado de aprendizaje de su unidad.
4. Abra `diagnostico-aula-123/diagnostico.html` en el navegador (también queda en `diagnostico.md`; desde el navegador puede imprimirlo o guardarlo como PDF). Empieza con un resumen por área y los hallazgos prioritarios. Cada criterio sale como cumple, parcial, no cumple, no aplica o **no verificable** (no se pudo comprobar automáticamente: el informe le dice dónde revisarlo a mano).
5. Pida las mejoras:

   > Recomiéndame mejoras para mi aula

6. Cuando aplique los cambios en el AVAC, vuelva a diagnosticar y pida:

   > Compara mi diagnóstico inicial con el final

Puede diagnosticar cualquier aula en la que usted pueda editar: la del periodo actual, una de un periodo anterior o un aula de práctica. En todos los casos solo se lee el diseño.

**¿Quiere revisar otras cosas o dejar de lado algún criterio?** Dígaselo a la IA con sus palabras: ella escribe un archivo `mis-criterios.md` con sus criterios. Vea [Sus propios criterios](#sus-propios-criterios).

## Sus propios criterios

El diagnóstico usa unos criterios base ([lista completa](docs/CRITERIOS.md)). Usted puede **agregar criterios suyos** y **dejar de usar** criterios base que no aplican a su aula, con un archivo de texto sencillo, `mis-criterios.md`.

La forma más fácil: cuando la IA se lo ofrezca antes de evaluar, descríbale con sus palabras qué quiere revisar. La IA escribe el archivo, se lo muestra y lo usa cuando usted lo confirma. Se ve así:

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
- **No usar** lista los códigos de los criterios base que no quiere usar (aparecen en el diagnóstico).

Sus criterios solo dicen **qué revisar**. No cambian las reglas: nunca se leen datos de estudiantes.

## La sesión del AVAC

Al iniciar sesión, la herramienta guarda solo las cookies del AVAC (no las de su cuenta de Microsoft) en `~/.avac-gestion/sesiones/`, con permisos solo para usted. Cuando la sesión vence, le pide iniciar sesión de nuevo. Para borrarla, pida a la IA «cierra mi sesión del AVAC» o ejecute `avac-diag logout --todas`.

## Actualizar

Pegue en la pestaña Code:

> Actualiza la herramienta avac-gestion siguiendo la sección «Actualizar» de https://github.com/ctimbi/avac-gestion/blob/main/INSTALAR.md

## Para quien usa la terminal

### Como plugin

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

El plugin trae las skills; la herramienta de lectura `avac-diag` se instala aparte:

```bash
uv tool install https://github.com/ctimbi/avac-gestion/archive/refs/heads/main.zip
avac-diag instalar-navegador
avac-diag verificar
```

Sin el plugin, `avac-diag instalar-skills` copia las skills en `~/.claude/skills/` y `~/.agents/skills/` (Codex). Todos los comandos: [docs/CLI.md](docs/CLI.md).

### Con las versiones probadas

`uv tool install` no lee `uv.lock`: instala la versión más reciente de cada dependencia dentro de los rangos de `pyproject.toml`. Para usar exactamente las versiones con las que se probó (las de `uv.lock`):

```bash
git clone https://github.com/ctimbi/avac-gestion
cd avac-gestion
uv export --frozen --no-dev --no-emit-project --no-hashes --format requirements.txt -o restricciones.txt
uv tool install . --constraints restricciones.txt
avac-diag instalar-navegador
avac-diag instalar-skills
```

## Fundamento

Los criterios base se apoyan en los lineamientos del curso «Uso avanzado del AVAC con IA para la gestión académica» de la UPS, organizados en cinco áreas: diseño del aula; interacción y colaboración; tareas, rúbricas y retroalimentación; cuestionarios, banco de preguntas y lección; y libro de calificaciones y seguimiento. Puede usar la herramienta sin haber tomado ese curso.

## Para quien mantiene el repositorio

- Los criterios base están en `criterios/criterios.yaml`; cada uno indica su área. La lista legible está en `docs/CRITERIOS.md`. Los criterios propios del docente (`mis-criterios.md`) se describen en `docs/CLI.md`.
- El diseño y los contratos de datos están en `docs/DISENO.md`; el CLI, en `docs/CLI.md`. `INSTALAR.md` son las instrucciones que sigue la IA para instalar.
- Las skills (`skills/*/SKILL.md`) son las mismas para Claude, Codex y Gemini CLI. Cada herramienta tiene su manifiesto: `.claude-plugin/`, `.codex-plugin/` y `gemini-extension.json`. Al construir el paquete, `hatch_build.py` incluye las skills y los criterios dentro de él, para `instalar-skills` y `evaluar`.
- La versión se cambia solo en `src/avac_diag/__init__.py` y se copia en los tres manifiestos; `tests/test_version.py` avisa si no coinciden.
