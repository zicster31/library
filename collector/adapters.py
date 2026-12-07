# -*- coding: utf-8 -*-
"""Adaptadores: cada uno devuelve una lista de candidatos (dict) sin filtrar.

Candidato:
    titulo, url, texto (descripción/detalle), institucion?, lugar?,
    fecha_limite? (date), fecha_aprox? (bool), publicado? (date), ubicacion?, extra?
"""
from __future__ import annotations

import json
import re
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from textutils import clean, detect_ambitos, detect_tipo, fold, plazo_from_publication

USER_AGENT = "PortalPracticasBot/1.0 (+https://github.com/zicster31/library; uso personal, 1 lectura diaria)"
MAX_BYTES = 4_000_000


class FetchError(Exception):
    pass


class Http:
    """Cliente HTTP con reintentos, pausa entre peticiones al mismo host y robots.txt."""

    def __init__(self, delay: float = 1.0, timeout: int = 40, retries: int = 2, session=None):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es,ca;q=0.9,en;q=0.8"})
        self.delay = delay
        self.timeout = timeout
        self.retries = retries
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    # -- robots ------------------------------------------------------------ #
    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.s.get(base + "/robots.txt", timeout=10)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self._robots[base] = rp
                else:
                    self._robots[base] = None  # sin robots.txt útil => permitido
            except requests.RequestException:
                self._robots[base] = None
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    # -- peticiones -------------------------------------------------------- #
    def _wait(self, url: str):
        host = urlparse(url).netloc
        gap = time.time() - self._last.get(host, 0)
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self._last[host] = time.time()

    def get(self, url, *, headers=None, params=None, robots=True, allow_404=False, max_bytes=None):
        if robots and not self.allowed(url):
            raise FetchError("robots.txt no permite leer esta página")
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait(url)
            try:
                r = self.s.get(url, headers=headers, params=params, timeout=self.timeout)
            except requests.RequestException as e:
                last_exc = FetchError(f"{type(e).__name__}: {e}")
            else:
                if r.status_code == 404 and allow_404:
                    return None
                if r.status_code == 200:
                    if len(r.content) > (max_bytes or MAX_BYTES):
                        raise FetchError("respuesta demasiado grande")
                    return r
                last_exc = FetchError(f"HTTP {r.status_code}")
                if r.status_code in (400, 401, 403, 404, 410):
                    break  # no tiene sentido reintentar
                if r.status_code == 429:  # nos piden esperar: se respeta Retry-After (máx. 20 s)
                    try:
                        time.sleep(min(float(r.headers.get("Retry-After", 0)), 20))
                    except (TypeError, ValueError):
                        pass
            time.sleep(1.5 * (attempt + 1))
        raise last_exc or FetchError("error desconocido")

    def post_json(self, url, payload, *, headers=None):
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait(url)
            try:
                r = self.s.post(url, json=payload, headers=headers, timeout=self.timeout)
            except requests.RequestException as e:
                last_exc = FetchError(f"{type(e).__name__}: {e}")
            else:
                if r.status_code == 200:
                    return r
                last_exc = FetchError(f"HTTP {r.status_code}")
                if r.status_code in (400, 401, 403, 404, 410):
                    break
            time.sleep(1.5 * (attempt + 1))
        raise last_exc or FetchError("error desconocido")


# --------------------------------------------------------------------------- #
# Utilidades HTML
# --------------------------------------------------------------------------- #

_JUNK = ("script", "style", "noscript", "nav", "footer", "header", "form", "svg", "iframe")


def html_to_text(html: str, limit: int = 25000) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(list(_JUNK)):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    return clean(root.get_text(" "))[:limit]


def _safe_url(u: str) -> str | None:
    p = urlparse(u or "")
    return u if p.scheme in ("http", "https") and p.netloc else None


def _wants_detail(title: str) -> bool:
    """Prefiltro barato para no descargar el detalle de enlaces irrelevantes."""
    return bool(detect_tipo(title) or detect_ambitos(title))


# --------------------------------------------------------------------------- #
# HTML genérico (listado de enlaces + detalle opcional)
# --------------------------------------------------------------------------- #


def fetch_html(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    r = http.get(src["url"])
    soup = BeautifulSoup(r.text, "lxml")
    sel = src.get("selector", "a[href]")
    inc = re.compile(src["incluir_regex"], re.I) if src.get("incluir_regex") else None
    exc = re.compile(src["excluir_regex"], re.I) if src.get("excluir_regex") else None
    out: list[dict] = []
    seen: set[str] = set()
    for el in soup.select(sel):
        a = el if el.name == "a" else el.find("a", href=True)
        if not a or not a.get("href"):
            continue
        url = _safe_url(urljoin(src["url"], a["href"].split("#")[0]))
        title = clean(a.get_text(" ")) or clean(el.get_text(" "))
        if not url or url in seen or len(title) < 8 or len(title) > 220:
            continue
        if inc and not inc.search(title + " " + url):
            continue
        if exc and exc.search(title + " " + url):
            continue
        seen.add(url)
        ctx = clean(el.get_text(" ")) if el is not a else ""
        out.append({"titulo": title, "url": url, "texto": ctx})
    if not src.get("detalle", True):
        return out
    maxd = int(src.get("max_detalle", 30))
    n = 0
    for c in out:
        if c["url"] in known_urls or not _wants_detail(c["titulo"]) and not src.get("detalle_todos"):
            continue
        if n >= maxd:
            break
        n += 1
        try:
            d = http.get(c["url"])
            ctype = str((getattr(d, "headers", None) or {}).get("content-type", "")).lower()
            if "pdf" in ctype or c["url"].lower().split("?")[0].endswith(".pdf"):
                continue  # un PDF no es texto legible: se queda solo con el título
            c["texto"] = clean(c["texto"] + " " + html_to_text(d.text))
        except FetchError:
            continue  # el detalle es opcional; el candidato sigue con lo que tiene
    return out


# --------------------------------------------------------------------------- #
# Página de programa (la propia página es la «oferta»)
# --------------------------------------------------------------------------- #


def fetch_pagina(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    """Vigila una página de programa de prácticas (convocatorias anuales, programas abiertos…).

    La página entera se analiza como una única oferta: plazo, remuneración, idioma y si exige
    título salen del propio texto. Si la página desaparece, la fuente falla y se ve en «Fuentes».
    """
    r = http.get(src["url"])
    texto = html_to_text(r.text)
    if len(texto) < 200:
        raise FetchError("la página no tiene texto legible (¿necesita JavaScript?)")
    return [{"titulo": src.get("titulo") or src["nombre"], "url": src["url"], "texto": texto}]


# --------------------------------------------------------------------------- #
# RSS / Atom
# --------------------------------------------------------------------------- #


def fetch_rss(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    r = http.get(src["url"], robots=False)
    soup = BeautifulSoup(r.content, "xml")
    out = []
    for it in soup.find_all(["item", "entry"]):
        title = clean(it.find("title").get_text(" ")) if it.find("title") else ""
        link = ""
        l = it.find("link")
        if l is not None:
            link = l.get("href") or clean(l.get_text())
        url = _safe_url(link)
        desc = ""
        for tag in ("content:encoded", "encoded", "description", "summary", "content"):
            e = it.find(tag)
            if e is not None:
                desc = html_to_text(e.get_text(), 8000) if "<" in e.get_text() else clean(e.get_text(" "))
                break
        if title and url:
            out.append({"titulo": title, "url": url, "texto": desc})
    if src.get("detalle", False):
        n = 0
        for c in out:
            if c["url"] in known_urls or n >= int(src.get("max_detalle", 30)) or not _wants_detail(c["titulo"]):
                continue
            n += 1
            try:
                c["texto"] = clean(c["texto"] + " " + html_to_text(http.get(c["url"]).text))
            except FetchError:
                pass
    return out


# --------------------------------------------------------------------------- #
# WordPress REST
# --------------------------------------------------------------------------- #


def fetch_wp_json(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    out = []
    base = src["url"].rstrip("/")
    for page in range(1, int(src.get("paginas", 3)) + 1):
        r = http.get(
            f"{base}/wp-json/wp/v2/posts",
            params={"per_page": 50, "page": page, "orderby": "date", "_fields": "id,link,title,content,excerpt,date"},
            robots=False,
            allow_404=True,
        )
        if r is None:
            break
        try:
            posts = r.json()
        except ValueError as e:
            raise FetchError(f"JSON no válido: {e}")
        if not isinstance(posts, list):
            raise FetchError("respuesta WordPress inesperada")
        for p in posts:
            url = _safe_url(p.get("link", ""))
            title = clean(BeautifulSoup((p.get("title") or {}).get("rendered", ""), "lxml").get_text(" "))
            body = html_to_text((p.get("content") or {}).get("rendered", "") or (p.get("excerpt") or {}).get("rendered", ""))
            if url and title:
                out.append({"titulo": title, "url": url, "texto": body})
        if len(posts) < 50:
            break
    return out


# --------------------------------------------------------------------------- #
# SmartRecruiters (API pública de ofertas)
# --------------------------------------------------------------------------- #


def fetch_smartrecruiters(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    company = src["empresa"]
    base = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
    out, offset = [], 0
    while offset < 500:
        r = http.get(base, params={"limit": 100, "offset": offset}, robots=False)
        data = r.json()
        content = data.get("content") or []
        for p in content:
            loc = p.get("location") or {}
            lugar = ", ".join(x for x in [loc.get("city"), loc.get("country", "").upper()] if x)
            out.append(
                {
                    "titulo": clean(p.get("name", "")),
                    "url": f"https://jobs.smartrecruiters.com/{company}/{p.get('id')}",
                    "texto": "",
                    "lugar": lugar,
                    "_ref": p.get("ref"),
                    "extra": {"departamento": (p.get("department") or {}).get("label")},
                }
            )
        offset += len(content)
        if not content or offset >= int(data.get("totalFound", 0)):
            break
    n = 0
    for c in out:
        if c["url"] in known_urls or not _wants_detail(c["titulo"]) or n >= int(src.get("max_detalle", 40)):
            continue
        n += 1
        try:
            d = http.get(c["_ref"], robots=False).json()
            secs = ((d.get("jobAd") or {}).get("sections")) or {}
            parts = [html_to_text((s or {}).get("text", ""), 6000) for s in secs.values()]
            c["texto"] = clean(" ".join(parts))
        except (FetchError, ValueError, AttributeError):
            continue
    for c in out:
        c.pop("_ref", None)
    return out


# --------------------------------------------------------------------------- #
# XML genérico (p. ej. Feina Activa)
# --------------------------------------------------------------------------- #

_TITLE_KEYS = ("title", "titol", "titulo", "nom", "name", "puesto", "position", "oferta", "denominacio", "denominacion", "lloc")
_URL_KEYS = ("url", "link", "enllac", "enlace", "href", "urloferta")
_ORG_KEYS = ("empresa", "company", "organization", "organitzacio", "entitat", "organismo", "employer")
_LOC_KEYS = ("poblacio", "municipi", "localitat", "location", "ubicacion", "localidad", "lloc", "city", "provincia")


def _flatten(el: ET.Element) -> dict[str, str]:
    d: dict[str, str] = {}
    for sub in el.iter():
        tag = sub.tag.split("}")[-1].lower()
        txt = clean(sub.text or "")
        if txt and tag not in d:
            d[tag] = txt
    return d


def fetch_xml_generic(src: dict, http: Http, known_urls: set[str]) -> list[dict]:
    r = http.get(src["url"], robots=False, max_bytes=int(src.get("max_bytes", 40_000_000)))
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError as e:
        raise FetchError(f"XML no válido: {e}")
    # los registros son los hijos más repetidos del nodo raíz (o del primer nivel)
    kids = list(root)
    # contenedor intermedio con registros repetidos: <root><ofertas><oferta/><oferta/></ofertas></root>
    if len(kids) == 1 and len(kids[0]) > 1 and len({k.tag for k in kids[0]}) == 1:
        kids = list(kids[0])
    if not kids:
        raise FetchError("XML sin registros")
    out = []
    for rec in kids:
        f = _flatten(rec)

        def pick(keys):
            for k in keys:
                if k in f:
                    return f[k]
            return ""

        title = pick(_TITLE_KEYS)
        url = _safe_url(pick(_URL_KEYS)) or src.get("url_publica") or src["url"]
        if not title:
            continue
        texto = " ".join(f.values())
        out.append({"titulo": title, "url": url, "texto": texto, "institucion": pick(_ORG_KEYS) or None, "lugar": pick(_LOC_KEYS) or None})
    return out


# --------------------------------------------------------------------------- #
# BOE (sumario diario, API de datos abiertos)
# --------------------------------------------------------------------------- #

BOE_TITLE = re.compile(
    r"\b(becas?|practicas|ayudas? (?:para|de) (?:la )?(?:formacion|practicas)|programa de formacion|"
    r"formacion (?:practica|de (?:archiv|biblioteca|documental))|plazas? de formacion)\b",
    re.I,
)
BOE_TITLE_EXCLUDE = re.compile(
    r"(libros? de texto|comedor|transporte escolar|vivienda|alquiler|erasmus|predoctoral|contratos? predoctoral|"
    r"\bFPU\b|\bFPI\b|doctorado|doctoral|licitacion|oposicion|bolsa de empleo|adjudicacion|"
    r"por (?:la|el) que se (?:conceden|adjudican|resuelve|aprueba la relacion|publica la (?:concesion|relacion|resolucion))|"
    r"corrigen errores|publica el convenio|convenio (?:con|de colaboracion)|"
    r"se publica la (?:concesion|resolucion de adjudicacion)|becas? (?:concedidas|adjudicadas)|"
    r"relacion de (?:admitid|beneficiari)|lista de admitid|correccion de errores|modificacion de la convocatoria)",
    re.I,
)

# (regex sobre departamento+título plegado, nombre a mostrar)
RECONOCIDAS = [
    (r"congreso de los diputados|diputacion permanente", "Congreso de los Diputados"),
    (r"\bsenado\b", "Senado"),
    (r"cortes generales", "Cortes Generales"),
    (r"tribunal constitucional", "Tribunal Constitucional"),
    (r"consejo de estado", "Consejo de Estado"),
    (r"tribunal de cuentas", "Tribunal de Cuentas"),
    (r"tribunal supremo", "Tribunal Supremo"),
    (r"defensor del pueblo", "Defensor del Pueblo"),
    (r"consejo general del poder judicial", "Consejo General del Poder Judicial"),
    (r"junta electoral central", "Junta Electoral Central"),
    (r"banco de espana", "Banco de España"),
    (r"consejo superior de investigaciones cientificas|\bcsic\b", "CSIC"),
    (r"instituto nacional de estadistica", "INE"),
    (r"centro de investigaciones sociologicas", "CIS"),
    (r"comision nacional de los mercados y la competencia|\bcnmc\b", "CNMC"),
    (r"comision nacional del mercado de valores|\bcnmv\b", "CNMV"),
    (r"instituto cervantes", "Instituto Cervantes"),
    (r"museo (?:nacional )?del prado", "Museo del Prado"),
    (r"reina sofia", "Museo Reina Sofía"),
    (r"thyssen", "Museo Thyssen"),
    (r"biblioteca nacional", "Biblioteca Nacional de España"),
    (r"patrimonio nacional", "Patrimonio Nacional"),
    (r"archivo historico nacional|archivos estatales", "Archivos Estatales"),
    (r"fundacion espanola para la ciencia y la tecnologia|\bfecyt\b", "FECYT"),
    (r"instituto de salud carlos iii", "Instituto de Salud Carlos III"),
    (r"agencia espanola de proteccion de datos", "Agencia Española de Protección de Datos"),
    (r"centro de estudios politicos y constitucionales", "CEPC"),
    (r"ministerio de cultura", "Ministerio de Cultura"),
    (r"instituto geografico nacional", "Instituto Geográfico Nacional"),
    (r"agencia estatal de meteorologia|\baemet\b", "AEMET"),
    (r"real academia", "Real Academia"),
]
_RECONOCIDAS_RX = [(re.compile(p, re.I), n) for p, n in RECONOCIDAS]


def reconocida(dept: str, title: str) -> str | None:
    t = fold(f"{dept} {title}")
    for rx, name in _RECONOCIDAS_RX:
        if rx.search(t):
            return name
    return None


def _xml_name(el: ET.Element) -> str:
    n = el.get("nombre") or ""
    if not n:
        c = el.find("nombre")
        n = c.text if c is not None and c.text else ""
    return clean(n)


def _xml_code(el: ET.Element) -> str:
    return (el.get("num") or el.get("codigo") or "").strip().upper()


def _strip_ns(root: ET.Element):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def _section_ok(code: str, name: str) -> bool:
    n = fold(name)
    if code in ("3", "5B"):
        return True
    return n.startswith("iii") or "otras disposiciones" in n or "otros anuncios oficiales" in n


def parse_boe_sumario(xml_bytes: bytes) -> list[dict]:
    """Extrae los items de las secciones III y V-B: [{id,titulo,dept,url_html,url_xml}]."""
    root = ET.fromstring(xml_bytes)
    _strip_ns(root)
    items = []
    for sec in root.iter("seccion"):
        if not _section_ok(_xml_code(sec), _xml_name(sec)):
            continue
        for dep in sec.iter("departamento"):
            dname = _xml_name(dep)
            for it in dep.iter("item"):
                def tx(tag):
                    e = it.find(tag)
                    return clean(e.text) if e is not None and e.text else ""

                items.append(
                    {
                        "id": tx("identificador"),
                        "titulo": tx("titulo"),
                        "dept": dname,
                        "url_html": tx("url_html"),
                        "url_xml": tx("url_xml"),
                        "url_pdf": tx("url_pdf"),
                    }
                )
    return items


def boe_doc_text(xml_bytes: bytes) -> str:
    soup = BeautifulSoup(xml_bytes, "xml")
    txt = soup.find("texto")
    return clean((txt or soup).get_text(" "))[:30000]


def fetch_boe(src: dict, http: Http, known_urls: set[str], today: date, ultimo_dia: date | None) -> tuple[list[dict], date]:
    """Lee los sumarios desde `ultimo_dia`+1 hasta hoy. Devuelve (candidatos, ultimo_dia_leido)."""
    dias_atras = int(src.get("dias_primera_vez", 60))  # también es el tope si el workflow estuvo parado
    start = (ultimo_dia + timedelta(days=1)) if ultimo_dia else today - timedelta(days=dias_atras)
    start = max(start, today - timedelta(days=dias_atras))
    out: list[dict] = []
    d = start
    last_ok = ultimo_dia
    while d <= today:
        r = http.get(
            f"https://www.boe.es/datosabiertos/api/boe/sumario/{d:%Y%m%d}",
            headers={"Accept": "application/xml"},
            robots=False,
            allow_404=True,
        )
        if r is None and d >= today:
            # el sumario de hoy aún no está publicado: no se da por leído, se reintenta mañana
            break
        if r is not None:
            try:
                items = parse_boe_sumario(r.content)
            except ET.ParseError as e:
                raise FetchError(f"sumario del {d:%d/%m/%Y} no es XML válido: {e}")
            for it in items:
                title = it["titulo"]
                ft = fold(title)
                if not BOE_TITLE.search(ft) or BOE_TITLE_EXCLUDE.search(ft):
                    continue
                url = _safe_url(it["url_html"]) or f"https://www.boe.es/diario_boe/txt.php?id={it['id']}"
                cand = {
                    "titulo": title,
                    "url": url,
                    "texto": title,
                    "publicado": d,
                    "_dept": it["dept"],
                    "extra": {"boe": it["id"]},
                }
                src_xml = _safe_url(it["url_xml"])
                if src_xml and url not in known_urls:
                    try:
                        cand["texto"] = clean(title + " " + boe_doc_text(http.get(src_xml, robots=False).content))
                    except FetchError:
                        pass
                out.append(cand)
        last_ok = d
        d += timedelta(days=1)
    for c in out:
        dept, title = c.pop("_dept"), c["titulo"]
        name = reconocida(dept, title + " " + c["texto"][:600])
        c["institucion"] = name or dept.title()
        c["_reconocida"] = bool(name)
        fl, aprox = plazo_from_publication(c["texto"], c["publicado"])
        c["fecha_limite"], c["fecha_aprox"] = fl, aprox
    return out, (last_ok or today)


ADAPTERS = {
    "html": fetch_html,
    "rss": fetch_rss,
    "wp_json": fetch_wp_json,
    "smartrecruiters": fetch_smartrecruiters,
    "xml": fetch_xml_generic,
    "pagina": fetch_pagina,
}
