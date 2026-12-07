# -*- coding: utf-8 -*-
"""Recopilador diario de prácticas, becas y traineeships.

Uso:
    python collector/collect.py                 # ejecución normal (la hace GitHub Actions)
    python collector/collect.py --solo boe      # solo una(s) fuente(s), para depurar
    python collector/collect.py --hoy 2026-12-04

Genera:
    data/ofertas.json          ofertas vigentes (la web las lee)
    data/estado_fuentes.json   estado de cada fuente + fuentes manuales
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from adapters import ADAPTERS, FetchError, Http, fetch_boe  # noqa: E402
from textutils import (  # noqa: E402
    detect_ambitos,
    detect_tipo,
    extract_deadline_ex,
    fold,
    is_rolling,
    language_check,
    mentions_catalonia,
    pay_status,
    student_eligibility,
    trim,
)

try:
    from zoneinfo import ZoneInfo

    TZ = ZoneInfo("Europe/Madrid")
except Exception:  # pragma: no cover
    TZ = None

ROOT = Path(__file__).resolve().parent.parent
UBICACIONES = {"cataluna", "espana", "internacional"}
TIPOS_FUENTE = set(ADAPTERS) | {"boe"}
DIAS_MAX_SIN_FECHA_ACUMULATIVA = 60   # BOE: ofertas sin fecha, desde que se vieron por primera vez
DIAS_MAX_SIN_FECHA_OTRAS = 45         # resto: desde la primera vez que se vieron (una oferta sin fecha que sigue
                                      # listada meses después suele ser antigua)
MARGEN_FECHA_APROX = 3                # días extra de gracia si la fecha se calculó (festivos locales)
DIAS_CACHE_DESCARTADAS = 30
PAUSA_FALLOS = 7                      # tras tantos fallos seguidos, la fuente se pausa…
PAUSA_DIAS = 7                        # …y solo se reintenta una vez por semana (--solo la fuerza)
MOTIVOS_CACHEABLES = {"exige_titulo", "no_remunerada", "idioma", "ambito", "tipo", "no_reconocida"}


# --------------------------------------------------------------------------- #
# Configuración
# --------------------------------------------------------------------------- #


def load_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    ids = set()
    for s in cfg.get("automaticas", []):
        for k in ("id", "nombre", "tipo", "institucion", "ubicacion"):
            if not s.get(k):
                raise ValueError(f"Fuente automática sin '{k}': {s}")
        if s["tipo"] not in TIPOS_FUENTE:
            raise ValueError(f"Fuente '{s['id']}': tipo desconocido '{s['tipo']}'")
        if s["ubicacion"] not in UBICACIONES:
            raise ValueError(f"Fuente '{s['id']}': ubicacion desconocida '{s['ubicacion']}'")
        if s["tipo"] == "smartrecruiters":
            if not s.get("empresa"):
                raise ValueError(f"Fuente '{s['id']}': falta 'empresa'")
        elif not s.get("url"):
            raise ValueError(f"Fuente '{s['id']}': falta 'url'")
        if s["id"] in ids:
            raise ValueError(f"id duplicado: {s['id']}")
        ids.add(s["id"])
    for m in cfg.get("manuales", []):
        for k in ("id", "nombre", "institucion", "ubicacion", "url"):
            if not m.get(k):
                raise ValueError(f"Fuente manual sin '{k}': {m}")
        if m["ubicacion"] not in UBICACIONES:
            raise ValueError(f"Fuente manual '{m['id']}': ubicacion desconocida")
        if m["id"] in ids:
            raise ValueError(f"id duplicado: {m['id']}")
        ids.add(m["id"])
    pids = set()
    for p in cfg.get("portales", []):
        for k in ("id", "nombre", "url", "categoria"):
            if not p.get(k):
                raise ValueError(f"Portal sin '{k}': {p}")
        if p["id"] in pids:
            raise ValueError(f"id de portal duplicado: {p['id']}")
        pids.add(p["id"])
    return cfg


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------- #
# Procesado de candidatos
# --------------------------------------------------------------------------- #

_TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}


def norm_url(url: str) -> str:
    p = urlparse(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k.lower() not in _TRACKING]
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", urlencode(q), ""))


def offer_id(url: str) -> str:
    return hashlib.sha1(norm_url(url).encode("utf-8")).hexdigest()[:12]


def vencida(fecha_iso: str | None, aprox: bool, today: date) -> bool:
    """¿Ha pasado el plazo? Las fechas calculadas (días hábiles) tienen 3 días de gracia."""
    if not fecha_iso:
        return False
    fl = date.fromisoformat(fecha_iso)
    if aprox:
        fl += timedelta(days=MARGEN_FECHA_APROX)
    return fl < today


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


# instituciones internacionales de primer nivel: los agregadores (EuroBrussels, Impactpool…)
# traen ofertas de todo tipo de organizaciones y solo se aceptan las de esta lista
INTL_NOMBRES = re.compile(
    r"\b(european (?:commission|parliament|council|court|central bank|investment bank|data protection supervisor|"
    r"external action service|medicines agency|patent office|space agency|southern observatory)|"
    r"council of the european union|court of justice of the european union|eurostat|publications office of the european union|"
    r"united nations|unesco|unhcr|unicef|cern|oecd|ocde|nato|otan|international monetary fund|world bank|"
    r"world trade organization|world intellectual property|international labour|world health organization|"
    r"international atomic energy|international telecommunication|food and agriculture organization|"
    r"european molecular biology|library of congress|british library|biblioth[eè]que nationale)\b",
    re.I,
)
# bibliotecas, archivos y centros de renombre (para las listas de empleo de ALA, ARL, SAA…)
INTL_BIBLIOTECAS = re.compile(
    r"\b(national library|national archives|library of congress|british library|bodleian|smithsonian|getty|"
    r"new york public library|harvard|yale|princeton|stanford|columbia university|massachusetts institute|"
    r"university of oxford|oxford university|university of cambridge|cambridge university|biblioth[eè]que nationale|"
    r"archives nationales|biblioteca nacional|european university institute|vatican|internet archive|wikimedia|europeana|"
    r"national gallery|british museum|louvre|metropolitan museum|rijksmuseum|library and archives canada)\b",
    re.I,
)
# siglas: solo en mayúsculas, para no confundir WHO con «who» ni ESA con «esa»
INTL_SIGLAS = re.compile(r"\b(?:UN|UNDP|UNOG|ECB|EIB|EEAS|EUIPO|ESA|ESO|EMBL|WHO|WTO|WIPO|ILO|IAEA|ITU|FAO|IMF|EMA|ECDC|EDPS)\b")


def es_internacional_reconocida(texto: str) -> bool:
    return bool(INTL_NOMBRES.search(texto) or INTL_BIBLIOTECAS.search(texto) or INTL_SIGLAS.search(texto))


# súbelo cuando cambien las reglas de descarte: invalida la caché de descartadas
REGLAS_VERSION = "7"


_GRADUATE_SCHEME = re.compile(r"\bgraduate (?:trainee|training|scheme|programme|program)\b", re.I)
# áreas afines que se aceptan en el título de las instituciones de primer nivel
_ADYACENTE = re.compile(
    r"\binformation\b|informacion|informatic|\bdata\b|datos|\bdigital\b|document|\brecords?\b|archiv|librar|bibliot|knowledge|"
    r"conocimiento|administrat|publications?\b|\bweb\b|content|metadata|repositor|curat|open science|\bit\b|"
    r"information technolog|software|communication tools",
    re.I,
)
_PALABRAS_INDICE = {
    "paid", "unpaid", "internship", "internships", "traineeship", "traineeships", "trainee", "trainees", "job", "jobs",
    "listing", "listings", "residency", "residencies", "opportunities", "opportunity", "vacancies", "vacancy", "new",
    "programme", "programmes", "program", "programs", "student", "students", "and", "or", "of", "the", "for", "in", "at",
    "beca", "becas", "practicas", "ofertas", "oferta", "stage", "stages", "placement", "placements", "all", "view",
    "search", "find", "apply", "careers", "career", "work", "with", "us", "fellowship", "fellowships", "short", "term",
}


def es_titulo_generico(titulo: str) -> bool:
    """True si el título no dice nada más que «prácticas», «trainees», «ofertas»… (índices y menús)."""
    palabras = [w for w in re.findall(r"[a-z0-9]+", fold(titulo).lower()) if w not in _PALABRAS_INDICE]
    return len(palabras) == 0


def process_candidate(c: dict, src: dict, today: date) -> tuple[dict | None, str]:
    """Aplica las reglas de la usuaria. Devuelve (oferta|None, motivo_de_descarte)."""
    titulo, url, texto = c["titulo"], c["url"], c.get("texto", "")
    full = f"{titulo} {texto}"

    if _GRADUATE_SCHEME.search(fold(titulo)):
        return None, "exige_titulo"  # «graduate trainee/scheme/programme»: piden título terminado
    # en listados de enlaces (html/rss/página) el TÍTULO debe decir que es una práctica/beca:
    # si no, se cuelan menús, portales de empleo y puestos normales
    if src["tipo"] in ("html", "rss", "pagina"):
        tipo = detect_tipo(titulo)
    else:
        tipo = detect_tipo(titulo, texto) or src.get("tipo_por_defecto")
    if not tipo:
        return None, "tipo"
    if es_titulo_generico(titulo):
        return None, "tipo"  # «Paid internships», «Trainees»…: es un índice, no una oferta
    if src.get("tipo_por_defecto") and detect_tipo(titulo) is None and fold(titulo).strip() and _excluded_title(titulo):
        return None, "tipo"

    # el ámbito se busca en el título y el arranque del texto (no en menús ni pies de página)
    ambitos = detect_ambitos(f"{titulo} {texto[:700]}")
    reconocida = bool(c.get("_reconocida"))
    # para decidir si es de Cataluña solo se mira el título, la institución y el arranque del texto
    lugar_txt = f"{titulo} {c.get('institucion') or ''} {c.get('lugar') or ''} {texto[:600]}"
    if src["tipo"] == "boe":
        ambitos = detect_ambitos(full)
        if reconocida:
            ambitos = ambitos or ["General (revisar modalidades)"]
        elif not (ambitos and mentions_catalonia(lugar_txt)):
            return None, "no_reconocida" if ambitos else "ambito"
    elif not ambitos:
        if src.get("ambito_por_defecto"):
            ambitos = list(src["ambito_por_defecto"])
        elif src.get("prioritaria") and _ADYACENTE.search(fold(titulo)):
            # instituciones de primer nivel: además de archivos/bibliotecas/datos se aceptan
            # áreas afines en el título (administración, informática, información, digital…)
            ambitos = ["Áreas afines (administración, TI, información)"]
        else:
            return None, "ambito"

    if src.get("solo_reconocidas") and not es_internacional_reconocida(f"{titulo} {c.get('institucion') or ''} {texto[:1200]}"):
        return None, "no_reconocida"

    idiomas, lang_drop = language_check(full)
    if lang_drop:
        return None, "idioma"

    elig = src.get("admite_estudiantes") or student_eligibility(full)
    if elig == "no":
        return None, "exige_titulo"  # solo se muestran las que se pueden pedir sin el título

    pay, importe = pay_status(full)
    if src.get("remunerada") is True and pay != "no":
        pay = "si"
    if pay == "no":
        return None, "no_remunerada"

    deadline, aprox = c.get("fecha_limite"), bool(c.get("fecha_aprox"))
    if not deadline:
        deadline, aprox = extract_deadline_ex(full, today)
    rolling = is_rolling(full) or bool(src.get("abierta_todo_el_ano"))
    if deadline and vencida(deadline.isoformat(), aprox, today):
        return None, "caducada"
    if not deadline and (src.get("requiere_fecha") or src["tipo"] == "pagina") and not rolling:
        return None, "sin_fecha"
    if deadline:
        fecha_estado = "fecha"
    elif rolling:
        fecha_estado = "abierta"
    else:
        fecha_estado = "no_detectada"

    ubic = c.get("ubicacion") or src["ubicacion"]
    if src["ubicacion"] == "espana" and mentions_catalonia(lugar_txt):
        ubic = "cataluna"

    desc = trim(texto.replace(titulo, "", 1) if texto else "", 320)
    offer = {
        "id": offer_id(url),
        "titulo": titulo,
        "url": url,
        "institucion": c.get("institucion") or src["institucion"],
        "lugar": c.get("lugar") or src.get("lugar") or "",
        "ubicacion": ubic,
        "tipo": tipo,
        "ambitos": ambitos,
        "fecha_limite": _iso(deadline),
        "fecha_estado": fecha_estado,
        "fecha_aprox": aprox if deadline else False,
        "remunerada": pay,
        "importe": importe,
        "idiomas": idiomas,
        "admite_estudiantes": elig,
        "descripcion": desc,
        "fuente": src["id"],
        "fuente_nombre": src["nombre"],
        "primera_vez": today.isoformat(),
        "ultima_vez": today.isoformat(),
    }
    return offer, "ok"


def _excluded_title(title: str) -> bool:
    from textutils import _TITLE_EXCLUDE

    return bool(_TITLE_EXCLUDE.search(fold(title)))


# --------------------------------------------------------------------------- #
# Ejecución
# --------------------------------------------------------------------------- #


def today_madrid() -> date:
    return (datetime.now(TZ) if TZ else datetime.now()).date()


def now_iso() -> str:
    return (datetime.now(TZ) if TZ else datetime.now()).replace(microsecond=0).isoformat()


def run(cfg: dict, prev_ofertas: dict, prev_estado: dict, http: Http, today: date, solo: set[str] | None = None,
        cache: dict | None = None):
    prev_list = prev_ofertas.get("ofertas", []) if isinstance(prev_ofertas, dict) else []
    if prev_list and prev_ofertas.get("reglas") != REGLAS_VERSION:
        prev_list = []  # las reglas cambiaron: todo se reevalúa desde cero con las reglas nuevas
    prev_by_src: dict[str, list[dict]] = defaultdict(list)
    for o in prev_list:
        prev_by_src[o.get("fuente", "")].append(o)
    prev_status = {s["id"]: s for s in prev_estado.get("fuentes", [])} if isinstance(prev_estado, dict) else {}

    kept: dict[str, list[dict]] = {}
    statuses: list[dict] = []
    ahora = now_iso()
    if cache is None:
        cache = {}
    for u in [u for u, f in cache.items() if (today - date.fromisoformat(f)).days > DIAS_CACHE_DESCARTADAS]:
        del cache[u]  # las descartadas se vuelven a evaluar pasado un tiempo

    for src in cfg["automaticas"]:
        sid = src["id"]
        base = {
            "id": sid,
            "nombre": src["nombre"],
            "institucion": src["institucion"],
            "ubicacion": src["ubicacion"],
            "url": src.get("url") or f"https://jobs.smartrecruiters.com/{src.get('empresa')}",
            "tipo": src["tipo"],
            "nota": src.get("nota", ""),
        }
        old = prev_status.get(sid, {})
        if src.get("activa", True) is False or (solo and sid not in solo):
            if old:
                statuses.append({**old, **{k: base[k] for k in ("nombre", "institucion", "ubicacion", "url", "tipo", "nota")}})
                kept[sid] = prev_by_src.get(sid, [])
            elif src.get("activa", True) is False:
                statuses.append({**base, "estado": "desactivada", "ultima_lectura": None, "ultimo_ok": None, "fallos_consecutivos": 0,
                                 "error": None, "encontradas": 0, "validas": 0, "descartadas": {}})
            continue

        # una fuente que lleva días caída no merece 3 reintentos diarios: se reintenta cada PAUSA_DIAS
        if (not (solo and sid in solo) and old.get("ultima_lectura")
                and int(old.get("fallos_consecutivos", 0)) >= PAUSA_FALLOS
                and old.get("estado") in ("error", "sin_resultados")):
            try:
                ult = date.fromisoformat(str(old["ultima_lectura"])[:10])
            except ValueError:
                ult = None
            if ult and 0 <= (today - ult).days < PAUSA_DIAS:
                statuses.append({**old, **{k: base[k] for k in ("nombre", "institucion", "ubicacion", "url", "tipo", "nota")}})
                kept[sid] = prev_by_src.get(sid, [])
                continue

        known = {o["url"] for o in prev_by_src.get(sid, [])} | set(cache)
        prev_known = {o["url"]: o for o in prev_by_src.get(sid, [])}
        acumulativa = src["tipo"] == "boe"
        try:
            if src["tipo"] == "boe":
                ultimo = None
                if old.get("ultimo_dia_leido"):
                    ultimo = date.fromisoformat(old["ultimo_dia_leido"])
                cands, ultimo_dia = fetch_boe(src, http, known, today, ultimo)
            else:
                cands = ADAPTERS[src["tipo"]](src, http, known)
                ultimo_dia = None
        except Exception as e:  # una fuente nunca debe tumbar a las demás
            msg = f"{type(e).__name__}: {e}"[:300]
            fallos = int(old.get("fallos_consecutivos", 0)) + 1
            statuses.append({**base, "estado": "error", "ultima_lectura": ahora, "ultimo_ok": old.get("ultimo_ok"),
                             "fallos_consecutivos": fallos, "error": msg, "encontradas": 0,
                             "validas": len(prev_by_src.get(sid, [])), "descartadas": {},
                             **({"ultimo_dia_leido": old["ultimo_dia_leido"]} if old.get("ultimo_dia_leido") else {})})
            kept[sid] = prev_by_src.get(sid, [])
            continue

        desc: Counter = Counter()
        valid: dict[str, dict] = {}
        for c in cands:
            if c["url"] in prev_known:  # ya evaluada: se conserva con su historial
                o = dict(prev_known[c["url"]])
                o["ultima_vez"] = today.isoformat()
                valid[o["id"]] = o
                continue
            if c["url"] in cache:  # descartada hace poco por una regla estable: no se vuelve a evaluar
                desc["en_cache"] += 1
                continue
            o, reason = process_candidate(c, src, today)
            if o is None:
                desc[reason] += 1
                if reason in MOTIVOS_CACHEABLES:
                    cache[c["url"]] = today.isoformat()
            else:
                valid[o["id"]] = o

        # una página que devuelve unos pocos enlaces y ninguno válido suele ser una página rota
        # (mantenimiento, cambio de maquetación): se conservan las ofertas anteriores
        pagina_rota = (not acumulativa) and not src.get("puede_estar_vacia") and bool(prev_by_src.get(sid)) and not valid and len(cands) < 3
        sin_resultados = ((not cands) and not acumulativa and not src.get("puede_estar_vacia")) or pagina_rota
        if sin_resultados and prev_by_src.get(sid):
            # la página se leyó pero no devolvió nada: probablemente cambió su maquetación.
            kept[sid] = prev_by_src[sid]
        elif acumulativa:
            merged = {o["id"]: o for o in prev_by_src.get(sid, [])}
            merged.update(valid)
            kept[sid] = list(merged.values())
        else:
            kept[sid] = list(valid.values())

        if sin_resultados:
            estado, err = "sin_resultados", "La fuente respondió pero no devolvió ninguna oferta utilizable (¿ha cambiado la web?). Se mantienen las ofertas anteriores."
        else:
            estado, err = "ok", None
        fallos = 0 if estado == "ok" else int(old.get("fallos_consecutivos", 0)) + 1
        st = {**base, "estado": estado, "ultima_lectura": ahora,
              "ultimo_ok": ahora if estado == "ok" else old.get("ultimo_ok"),
              "fallos_consecutivos": fallos, "error": err, "encontradas": len(cands),
              "validas": len(kept[sid]), "descartadas": dict(desc)}
        if ultimo_dia:
            st["ultimo_dia_leido"] = ultimo_dia.isoformat()
        statuses.append(st)

    # fuentes que ya no existen en la configuración: sus ofertas se retiran
    # ---- unir, caducar y deduplicar -------------------------------------- #
    final: dict[str, dict] = {}
    seen_titles: set[tuple[str, str, str]] = set()
    acumulativas = {s["id"] for s in cfg["automaticas"] if s["tipo"] == "boe"}
    for sid, lst in kept.items():
        for o in lst:
            fl = o.get("fecha_limite")
            if fl and vencida(fl, bool(o.get("fecha_aprox")), today):
                continue
            if not fl:
                if sid in acumulativas:
                    ref, limite = o.get("primera_vez"), DIAS_MAX_SIN_FECHA_ACUMULATIVA
                else:
                    ref, limite = o.get("primera_vez") or o.get("ultima_vez"), DIAS_MAX_SIN_FECHA_OTRAS
                if ref and (today - date.fromisoformat(ref)).days > limite:
                    continue
            key = (fold(o["titulo"]).strip(), fold(o["institucion"]).strip(), fold(o.get("lugar", "")).strip())
            if o["id"] in final or key in seen_titles:
                continue
            seen_titles.add(key)
            final[o["id"]] = o

    ofertas = sorted(final.values(), key=lambda o: (o["fecha_limite"] or "9999-99-99", fold(o["titulo"])))
    return ofertas, statuses


def build_outputs(cfg, ofertas, statuses, today):
    gen = now_iso()
    out_ofertas = {"generado": gen, "fecha": today.isoformat(), "reglas": REGLAS_VERSION, "total": len(ofertas), "ofertas": ofertas}
    ok = sum(1 for s in statuses if s["estado"] == "ok")
    err = sum(1 for s in statuses if s["estado"] == "error")
    sin = sum(1 for s in statuses if s["estado"] == "sin_resultados")
    out_estado = {
        "generado": gen,
        "fecha": today.isoformat(),
        "resumen": {"ofertas": len(ofertas), "fuentes_ok": ok, "fuentes_error": err, "fuentes_sin_resultados": sin,
                    "fuentes_total": len(statuses)},
        "fuentes": statuses,
        "manuales": cfg.get("manuales", []),
        "portales": cfg.get("portales", []),
    }
    return out_ofertas, out_estado


def step_summary(estado: dict) -> str:
    r = estado["resumen"]
    lines = [f"## Recopilación del {estado['fecha']}", "",
             f"**{r['ofertas']}** ofertas vigentes · fuentes OK: {r['fuentes_ok']} · con error: {r['fuentes_error']} · sin resultados: {r['fuentes_sin_resultados']}", "",
             "| Fuente | Estado | Encontradas | Válidas | Fallos seguidos | Detalle |", "|---|---|---|---|---|---|"]
    for s in estado["fuentes"]:
        det = (s.get("error") or "").replace("|", "/")
        lines.append(f"| {s['nombre']} | {s['estado']} | {s['encontradas']} | {s['validas']} | {s['fallos_consecutivos']} | {det} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "collector" / "sources.json"))
    ap.add_argument("--datos", default=str(ROOT / "data"))
    ap.add_argument("--hoy", help="fecha AAAA-MM-DD (para pruebas)")
    ap.add_argument("--solo", nargs="*", help="ids de fuentes a ejecutar")
    ap.add_argument("--pausa", type=float, default=1.0, help="segundos entre peticiones al mismo servidor")
    args = ap.parse_args(argv)

    cfg = load_config(Path(args.config))
    datos = Path(args.datos)
    today = date.fromisoformat(args.hoy) if args.hoy else today_madrid()
    prev_ofertas = read_json(datos / "ofertas.json", {})
    prev_estado = read_json(datos / "estado_fuentes.json", {})

    cache = read_json(datos / "cache_descartadas.json", {})
    if not isinstance(cache, dict) or cache.get("_reglas") != REGLAS_VERSION:
        cache = {}  # las reglas cambiaron: lo descartado con las reglas antiguas se reevalúa
    cache.pop("_reglas", None)
    http = Http(delay=args.pausa)
    ofertas, statuses = run(cfg, prev_ofertas, prev_estado, http, today, set(args.solo) if args.solo else None, cache)
    write_json(datos / "cache_descartadas.json", {"_reglas": REGLAS_VERSION, **dict(sorted(cache.items()))})
    out_ofertas, out_estado = build_outputs(cfg, ofertas, statuses, today)
    write_json(datos / "ofertas.json", out_ofertas)
    write_json(datos / "estado_fuentes.json", out_estado)

    summary = step_summary(out_estado)
    print(summary)
    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        with open(sp, "a", encoding="utf-8") as f:
            f.write(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
