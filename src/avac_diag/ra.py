"""Extract learning outcomes («Resultados de aprendizaje») from a syllabus.

From a PDF syllabus it also extracts the units table («Contenidos»): unit,
contents, the learning outcome of the unit and its achievement indicator.
"""

from __future__ import annotations

import re
from pathlib import Path

from avac_diag.config import ErrorUsuario
from avac_diag.html_utils import sin_acentos
from avac_diag.privacy import limpiar

_TITULO_RA = re.compile(r"resultados?\s+de(l)?\s+aprendizaje", re.IGNORECASE)
# Headings that usually follow the learning outcomes in a syllabus.
_SIGUIENTES = re.compile(
    r"^(\d+(\.\d+)*\.?\s*)?(contenidos?|unidades|unidad\s+\d|metodolog|estrategias|evaluaci|sistema\s+de\s+evaluaci|"
    r"bibliograf|recursos|perfil|criterios|cronograma|planificaci|competencias|actividades|"
    r"temas?|descripci|objetivos?|firmas?|aprobaci|docentes?)\b",
    re.IGNORECASE,
)
# An item: optional bullets («• •»), then «RA1.», «RA 2 -», «1.», or just the bullet.
_ITEM = re.compile(
    r"^\s*(?P<vinetas>(?:[•●▪◦*–\-]\s*)*)"
    r"(?:(?P<ra>RA\s*[-.]?\s*\d+)(?:\s*[:.)\-–])*\s*|(?P<num>\d{1,2})\s*[.)\-–]\s+)?(?P<texto>\S.*)$",
    re.IGNORECASE,
)
# Page headers/footers of the UPS syllabus PDFs («Página 1 de 4», «13-nov-2026 09:24:20», «público»).
_RUIDO = re.compile(
    r"^\s*(p[aá]gina\s+\d+\s+de\s+\d+|\d{1,2}-\w{3,4}-\d{4}\s+\d{1,2}:\d{2}(:\d{2})?(\s+p[aá]gina\s+\d+\s+de\s+\d+)?"
    r"|p[uú]blico|uso\s+interno)\s*$",
    re.IGNORECASE,
)
MAX_LINEAS_SECCION = 80
MAX_PAGINAS_PDF = 60
# A .docx is a zip: its main XML part is checked before it is decompressed
# (size, and compression ratio once it is over 1 MB).
MAX_BYTES_DOCX_XML = 20 * 1024 * 1024
MAX_RATIO_DOCX = 100
_MIN_BYTES_RATIO = 1024 * 1024


def _normalizar(s: str) -> str:
    """Lowercase, without diacritics; unlike html_utils.normalizar, whitespace is not collapsed."""
    return sin_acentos(s).lower()


def leer_texto(ruta: Path) -> str:
    sufijo = ruta.suffix.lower()
    if sufijo == ".pdf":
        try:
            import pdfplumber
        except ImportError as exc:  # pragma: no cover
            raise ErrorUsuario("Falta pdfplumber. Reinstale avac-diag.") from exc
        partes = []
        with pdfplumber.open(str(ruta)) as pdf:
            for pagina in pdf.pages[:MAX_PAGINAS_PDF]:
                partes.append(pagina.extract_text() or "")
        return "\n".join(partes)
    if sufijo == ".docx":
        return _texto_docx(ruta)
    if sufijo in (".txt", ".md", ".markdown"):
        return ruta.read_text(encoding="utf-8", errors="replace")
    raise ErrorUsuario("Formato no admitido. Use un archivo .pdf, .docx, .txt o .md.")


def _texto_docx(ruta: Path) -> str:
    """Paragraph text of a .docx (one line per paragraph; table cells included)."""
    import zipfile
    from xml.etree import ElementTree

    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(ruta) as z:
            info = z.getinfo("word/document.xml")
            sospechoso = (info.file_size > _MIN_BYTES_RATIO
                          and info.file_size > MAX_RATIO_DOCX * max(info.compress_size, 1))
            if info.file_size > MAX_BYTES_DOCX_XML or sospechoso:
                raise ErrorUsuario("El archivo .docx es demasiado grande o está comprimido de forma inusual.")
            raiz = ElementTree.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise ErrorUsuario("No se pudo leer el archivo .docx.") from exc
    lineas = []
    for parrafo in raiz.iter(f"{w}p"):
        lineas.append("".join(t.text or "" for t in parrafo.iter(f"{w}t")))
    return "\n".join(lineas)


def contiene_titulo_ra(texto: str) -> bool:
    """True when the text has a «Resultados de aprendizaje» heading."""
    return any(_TITULO_RA.search(_normalizar(ln)) and len(ln.strip()) <= 120 for ln in texto.splitlines())


def _es_titulo(linea: str) -> bool:
    limpia = linea.strip().lstrip("#").strip()
    if not limpia or len(limpia) > 90:
        return False
    if linea.lstrip().startswith("#"):
        return True
    letras = [c for c in limpia if c.isalpha()]
    mayus = letras and sum(c.isupper() for c in letras) / len(letras) > 0.8 and len(letras) > 6
    return bool(mayus or _SIGUIENTES.match(_normalizar(limpia)))


def _item(linea: str) -> tuple[str | None, str] | None:
    """(RA id or None, text) when the line starts a list item."""
    m = _ITEM.match(linea)
    if not m or not (m.group("vinetas") or m.group("ra") or m.group("num")):
        return None
    ident = re.sub(r"\s|[-.]", "", m.group("ra")).upper() if m.group("ra") else None
    return ident, m.group("texto").strip()


def _fin_de_seccion(linea: str) -> bool:
    """True when the line is the heading that follows the learning outcomes."""
    limpia = linea.strip().lstrip("#").strip()
    norm = _normalizar(limpia)
    if not limpia or _TITULO_RA.search(norm):
        return False
    item = _item(linea)
    if item and item[0]:
        return False  # «RA1 …» is always an outcome
    if _SIGUIENTES.match(norm) and len(limpia) <= 90:
        return True  # also numbered headings such as «4. Contenidos»
    return _es_titulo(linea) and not item


def _continua(linea: str) -> bool:
    """A wrapped line of the previous item (not table noise such as «EVALUACIÓN DE …»)."""
    primera = linea.split()[0] if linea.split() else ""
    letras = [c for c in primera if c.isalpha()]
    return not (len(letras) >= 4 and all(c.isupper() for c in letras))


def extraer_ra(texto: str) -> dict:
    lineas = [ln.rstrip() for ln in texto.splitlines() if not _RUIDO.match(ln)]
    inicio = None
    for i, ln in enumerate(lineas):
        if _TITULO_RA.search(_normalizar(ln)) and len(ln.strip()) <= 120:
            # Prefer the occurrence followed by item-like lines.
            siguientes = [x for x in lineas[i + 1:i + 6] if x.strip()]
            con_items = any(_item(x) for x in siguientes)
            if con_items or inicio is None:
                inicio = i
                if con_items:
                    break
    if inicio is None:
        return {"seccion_encontrada": False, "ra": [], "texto": texto.strip()}

    # Text on the heading line after the title (e.g. "Resultados de aprendizaje: RA1 ...").
    cabecera = lineas[inicio]
    m = _TITULO_RA.search(cabecera) or _TITULO_RA.search(_normalizar(cabecera))
    resto = cabecera[m.end():].strip(" :.-–\t") if m else ""
    seccion: list[str] = [resto] if resto else []
    for ln in lineas[inicio + 1:inicio + 1 + MAX_LINEAS_SECCION]:
        if ln.strip() and _fin_de_seccion(ln):
            break
        seccion.append(ln)

    items: list[dict] = []
    for ln in seccion:
        if not ln.strip():
            continue
        item = _item(ln)
        if item:
            items.append({"id": item[0] or f"RA{len(items) + 1}", "texto": item[1]})
        elif items and _continua(ln):
            items[-1]["texto"] = f"{items[-1]['texto']} {ln.strip()}"
    texto_seccion = "\n".join(x for x in seccion if x.strip()).strip()
    return {"seccion_encontrada": True, "ra": items, "texto": texto_seccion}


# Column of the units table, by keywords of its header (normalized, without accents).
_COLUMNAS_UNIDAD = (
    ("logro", ("indicador", "logro")),
    ("ra", ("resultado",)),
    ("contenidos", ("contenido",)),
    ("horas", ("hora",)),
    ("unidad", ("unidad",)),
)


def _columnas(cabecera: list[str | None]) -> dict[str, int]:
    columnas: dict[str, int] = {}
    for i, celda in enumerate(cabecera):
        texto = _normalizar(celda or "")
        for clave, palabras in _COLUMNAS_UNIDAD:
            if clave not in columnas and any(p in texto for p in palabras):
                columnas[clave] = i
                break
    return columnas


def _celda(fila: list[str | None], columnas: dict[str, int], clave: str) -> str:
    i = columnas.get(clave)
    valor = fila[i] if i is not None and i < len(fila) else None
    return " ".join((valor or "").split())


def _ra_de_unidad(texto: str, ra: list[dict]) -> str | None:
    """Id of the learning outcome whose text matches the one written in the unit row."""
    clave = _normalizar(" ".join(texto.split())).strip(" .")
    for item in ra:
        otro = _normalizar(" ".join(item["texto"].split())).strip(" .")
        if clave and otro and (clave == otro or clave in otro or otro in clave):
            return str(item["id"])
    return None


def extraer_unidades(ruta: Path, ra: list[dict] | None = None) -> list[dict]:
    """Rows of the units table of a PDF syllabus; [] when there is none (or not a PDF)."""
    if ruta.suffix.lower() != ".pdf":
        return []
    import pdfplumber

    unidades: list[dict] = []
    with pdfplumber.open(str(ruta)) as pdf:
        for pagina in pdf.pages[:MAX_PAGINAS_PDF]:
            for tabla in pagina.extract_tables() or []:
                if not tabla:
                    continue
                columnas = _columnas(tabla[0])
                if not {"unidad", "contenidos"} <= set(columnas):
                    continue
                for fila in tabla[1:]:
                    nombre = _celda(fila, columnas, "unidad")
                    if not nombre:
                        continue
                    i = columnas["contenidos"]
                    contenidos = [" ".join(x.split()) for x in ((fila[i] or "") if i < len(fila) else "").splitlines()
                                  if x.strip()]
                    texto_ra = _celda(fila, columnas, "ra")
                    horas = _celda(fila, columnas, "horas")
                    unidades.append({
                        "unidad": nombre,
                        "contenidos": contenidos,
                        "ra": _ra_de_unidad(texto_ra, ra or []),
                        "ra_texto": texto_ra,
                        "logro": _celda(fila, columnas, "logro"),
                        "horas": int(horas) if horas.isdigit() else None,
                    })
    return unidades


def extraer_desde_archivo(ruta: Path) -> dict:
    if not ruta.is_file():
        raise ErrorUsuario(f"No existe el archivo: {ruta}")
    texto = leer_texto(ruta)
    if not texto.strip():
        raise ErrorUsuario("No se pudo extraer texto del archivo (¿es un PDF escaneado?).")
    datos = extraer_ra(texto)
    try:
        unidades = extraer_unidades(ruta, datos["ra"])
    except Exception:  # noqa: BLE001 - the units table is optional
        unidades = []
    return limpiar({"version": 1, "fuente": ruta.name, **datos, "unidades": unidades})
