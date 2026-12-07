# -*- coding: utf-8 -*-
"""Utilidades de texto del recopilador.

Todo el análisis se hace sobre texto "plegado" (sin tildes, misma longitud que el
original) para que las expresiones regulares funcionen igual en español, catalán,
inglés y francés.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

# --------------------------------------------------------------------------- #
# Normalización
# --------------------------------------------------------------------------- #


def fold(s: str | None) -> str:
    """Quita tildes carácter a carácter (conserva la longitud) y unifica comillas."""
    out = []
    for ch in s or "":
        d = unicodedata.normalize("NFD", ch)
        out.append(d[0] if d else ch)
    return "".join(out).replace("’", "'").replace("`", "'")


def clean(s: str | None) -> str:
    """Colapsa espacios (incluidos \\xa0 y saltos de línea)."""
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


# --------------------------------------------------------------------------- #
# Fechas
# --------------------------------------------------------------------------- #

_MESES = {}
for _n, _names in enumerate(
    [
        ["enero", "gener", "january", "janvier", "jan", "ene"],
        ["febrero", "febrer", "february", "fevrier", "feb"],
        ["marzo", "marc", "march", "mars", "mar"],
        ["abril", "april", "avril", "apr", "abr"],
        ["mayo", "maig", "may", "mai"],
        ["junio", "juny", "june", "juin", "jun"],
        ["julio", "juliol", "july", "juillet", "jul"],
        ["agosto", "agost", "august", "aout", "aug", "ago"],
        ["septiembre", "setiembre", "setembre", "september", "septembre", "sept", "sep"],
        ["octubre", "october", "octobre", "oct"],
        ["noviembre", "novembre", "november", "nov"],
        ["diciembre", "desembre", "december", "decembre", "dec", "dic"],
    ],
    start=1,
):
    for _m in _names:
        _MESES[_m] = _n

_MES_RE = "|".join(sorted(_MESES, key=len, reverse=True))

_D_ISO = re.compile(r"(?<![\d-])(20\d{2})-(\d{1,2})-(\d{1,2})(?![\d-])")
_D_NUM = re.compile(r"(?<![\d.,/-])(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2}|\d{2})(?![\d])")
_D_DMY = re.compile(
    rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th|er)?\s*(?:de |d'|of |-)?\s*({_MES_RE})\b\.?,?\s*(?:de |del |of )?\s*(20\d{{2}})(?!\d)",
    re.I,
)
_D_MDY = re.compile(
    rf"\b({_MES_RE})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})(?!\d)",
    re.I,
)


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        if y < 100:
            y += 2000
        return date(y, m, d)
    except ValueError:
        return None


def dates_in(text: str) -> list[tuple[int, int, date]]:
    """Todas las fechas reconocibles: [(inicio, fin, fecha)] ordenadas, sin solapes."""
    t = fold(text)
    found: list[tuple[int, int, date]] = []
    for m in _D_ISO.finditer(t):
        d = _mk(int(m[1]), int(m[2]), int(m[3]))
        if d:
            found.append((m.start(), m.end(), d))
    for m in _D_NUM.finditer(t):
        d = _mk(int(m[3]), int(m[2]), int(m[1]))  # dd/mm/aaaa (formato europeo)
        if d:
            found.append((m.start(), m.end(), d))
    for m in _D_DMY.finditer(t):
        d = _mk(int(m[3]), _MESES[m[2].lower()], int(m[1]))
        if d:
            found.append((m.start(), m.end(), d))
    for m in _D_MDY.finditer(t):
        d = _mk(int(m[3]), _MESES[m[1].lower()], int(m[2]))
        if d:
            found.append((m.start(), m.end(), d))
    found.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    res: list[tuple[int, int, date]] = []
    last_end = -1
    for s, e, d in found:
        if s >= last_end:
            res.append((s, e, d))
            last_end = e
    return res


_DEADLINE_KW = re.compile(
    r"(deadline|closing date|closing\b|closes?\b|apply (?:by|before|until)|applications? (?:must|should)|"
    r"application (?:period|window|deadline)|submission (?:deadline|period)|last (?:date|day)|due (?:date|on)|date limite|"
    r"plazo|fecha limite|fecha de cierre|fecha fin|cierre de|cierra el|fecha de presentacion|"
    r"(?:solicitud\w*|candidatur\w*|inscripci\w*|presentacion|recepcion|applications?)[^.\d]{0,50}?(?:hasta el|until|by|before|fins al)|"
    r"(?:sol\W?licitud\w*|solicitud\w*|candidatur\w*|inscripci\w*|applications?) (?:del|from|de|between) (?=\d)|"
    r"applications? (?:open|are open)\b|"
    r"data limit|termini|fins al|fins el|avant le|cloture)",
    re.I,
)
_RANGE_LINK = re.compile(r"^\s*(?:-|–|—|to|al|a|hasta|fins(?: al)?|until|through|au|et)\s*$", re.I)
# "plazo de disfrute / duración / resolución…" no es el plazo de solicitud
_NOT_APPLY = re.compile(r"^\W{0,3}(?:de |del |para )?(?:el |la )?(?:disfrut|duraci|vigencia|ejecuci|justificaci|resoluci|resolucio|renuncia|pago)", re.I)

_D_DM = re.compile(
    rf"(?<![\d/.-])(\d{{1,2}})(?:st|nd|rd|th|er)?\s*(?:de |d'|of )?({_MES_RE})\b(?!\.?,?\s*(?:de |del |of )?\s*\d{{4}})",
    re.I,
)
_D_MD = re.compile(rf"\b({_MES_RE})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?![\d/]|,?\s*\d{{4}})", re.I)


def _infer_year(month: int, day: int, today: date) -> date | None:
    """Fecha sin año: la ocurrencia de este año si ya pasó hace poco (<=200 días) o es futura; si no, la del año próximo."""
    cand = _mk(today.year, month, day)
    if cand is None:
        return None
    if cand >= today or (today - cand).days <= 200:
        return cand
    return _mk(today.year + 1, month, day)


def _yearless(seg: str, today: date) -> date | None:
    found: list[tuple[int, date]] = []
    for m in _D_DM.finditer(seg):
        d = _infer_year(_MESES[m[2].lower()], int(m[1]), today)
        if d:
            found.append((m.start(), d))
    for m in _D_MD.finditer(seg):
        d = _infer_year(_MESES[m[1].lower()], int(m[2]), today)
        if d:
            found.append((m.start(), d))
    return min(found)[1] if found else None


def extract_deadline_ex(text: str, today: date) -> tuple[date | None, bool]:
    """Fecha límite a partir de palabras clave (plazo, deadline, termini…) -> (fecha, aproximada).

    Si hay varias, la más próxima que aún no ha pasado; si todas han pasado, la más reciente
    (para poder marcar la oferta como caducada). Las fechas sin año son aproximadas.
    """
    t = fold(text)
    dts = dates_in(text)
    exact: list[date] = []
    approx: list[date] = []
    for km in _DEADLINE_KW.finditer(t):
        if _NOT_APPLY.match(t[km.end(): km.end() + 30]):
            continue
        after = [x for x in dts if x[0] >= km.end() and x[0] - km.end() <= 110]
        if after:
            first = after[0]
            chosen = first[2]
            idx = dts.index(first)
            if idx + 1 < len(dts):
                nxt = dts[idx + 1]
                if nxt[0] - first[1] <= 14 and _RANGE_LINK.match(t[first[1]:nxt[0]]):
                    chosen = nxt[2]
            exact.append(chosen)
            continue
        yl = _yearless(t[km.end(): km.end() + 110], today)
        if yl:
            approx.append(yl)
    lo, hi = today.year - 1, today.year + 3
    pool = [(c, False) for c in exact if lo <= c.year <= hi] or [(c, True) for c in approx if lo <= c.year <= hi]
    if not pool:
        return None, False
    future = sorted(x for x in pool if x[0] >= today)
    return (future[0] if future else max(pool))


def extract_deadline(text: str, today: date) -> date | None:
    return extract_deadline_ex(text, today)[0]


_ROLLING_A = re.compile(
    r"(rolling (?:basis|admission|application|intake)|open until filled|until (?:the )?position is filled|"
    r"sin fecha limite|no (?:application )?deadline|convocatoria (?:permanentemente )?abierta|open call|"
    r"ongoing basis|permanentemente abiert[oa])",
    re.I,
)
_ROLLING_B = re.compile(
    r"(?:solicitud\w*|application\w*|inscripci\w*|candidatur\w*|convocatoria|aplicar|apply|presentar\w*|enviar|send|submit)"
    r"[^.]{0,70}?(?:todo el ano|tot l'any|all year(?: round)?|year[- ]round|throughout the year|at any time|"
    r"en cualquier momento|en qualsevol moment)|"
    r"(?:todo el ano|tot l'any|year[- ]round|all year(?: round)?|throughout the year)[^.]{0,40}?"
    r"(?:solicitud\w*|application\w*|inscripci\w*|candidatur\w*|convocatoria)",
    re.I,
)


def is_rolling(text: str) -> bool:
    t = fold(text)
    return bool(_ROLLING_A.search(t) or _ROLLING_B.search(t))


# --------------------------------------------------------------------------- #
# Plazos en días (BOE)
# --------------------------------------------------------------------------- #

_NUM_ES = {
    "un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "veinte": 20, "veinticinco": 25,
    "treinta": 30, "cuarenta": 40, "sesenta": 60,
}
_NUM_WORDS = "|".join(sorted(_NUM_ES, key=len, reverse=True))
_PLAZO_N = re.compile(rf"(?<!\w)(\d{{1,3}}|{_NUM_WORDS})\s+(dias|mes|meses)(?:\s+(habiles|naturales))?\b", re.I)
_APPLY_CTX = re.compile(r"(presentaci|solicitud|inscripci|candidatur|instancia|presentar|presentaran)", re.I)
_FIN_EXPLICITO = re.compile(
    r"(?:hasta el|finalizara el|finaliza el|terminara el|concluira el|ultimo dia[^.\d]{0,40}?(?:sera|es)? ?(?:el )?|"
    r"fecha limite[^.\d]{0,30}?(?:es|sera)? ?(?:el )?)\s*",
    re.I,
)


def spain_holidays(years: list[int]):
    try:
        import holidays  # type: ignore

        return holidays.Spain(years=years)
    except Exception:  # pragma: no cover - dependencia opcional
        return {}


def add_business_days(start: date, n: int) -> date:
    """n-ésimo día hábil (lun-vie, sin festivos nacionales) contando desde el día siguiente a `start`."""
    hol = spain_holidays([start.year, start.year + 1])
    d = start
    left = n
    while left > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in hol:
            left -= 1
    return d


def add_months(d: date, n: int) -> date:
    """Suma n meses de golpe, recortando al último día del mes si hace falta (31 ene + 1 mes = 28/29 feb)."""
    import calendar

    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_one_month(d: date) -> date:
    return add_months(d, 1)


def plazo_from_publication(text: str, published: date) -> tuple[date | None, bool]:
    """Fecha límite de una convocatoria publicada en el BOE -> (fecha, es_aproximada).

    Solo se miran frases que hablan de presentación/solicitud; así no se confunde con el
    plazo de disfrute ("hasta el 31 de diciembre de 2027") ni con el de resolución.
    Prioridad dentro de la frase: fecha explícita > plazo en días/meses.
    """
    t = fold(text)
    for sent in re.split(_SENT, t):
        if not _APPLY_CTX.search(sent):
            continue
        m = _FIN_EXPLICITO.search(sent)
        if m:
            for st, en, d in dates_in(sent[m.end(): m.end() + 60]):
                if st <= 3:
                    return d, False
                break
        if "plazo" not in sent:
            continue
        m = _PLAZO_N.search(sent)
        if m:
            raw = m.group(1).lower()
            n = int(raw) if raw.isdigit() else _NUM_ES.get(raw)
            unit = m.group(2).lower()
            kind = (m.group(3) or "habiles").lower()
            if n:
                if unit.startswith("mes"):
                    return add_months(published, n), True
                if kind == "naturales":
                    return published + timedelta(days=n), True
                return add_business_days(published, n), True
    return None, False


# --------------------------------------------------------------------------- #
# Idiomas
# --------------------------------------------------------------------------- #

ALLOWED_LANGS = {"es", "ca", "en"}

_LANG_PATTERNS = {
    "en": r"english|ingles|inglesa|angles|anglais",
    "es": r"spanish|espanol|espanola|castellano|castellana|castella|espagnol",
    "ca": r"catalan|catala|catalana",
    "fr": r"french|frances|francesa|francais|francaise|francophone",
    "de": r"german|aleman|alemana|alemany|deutsch|allemand",
    "it": r"italian|italiano|italiana|italien",
    "pt": r"portuguese|portugues|portuguesa|portugais",
    "nl": r"dutch|neerlandes|holandes|neerlandais|nederlands",
    "el": r"greek|griego|grec",
    "pl": r"polish|polaco|polonais",
    "ru": r"russian|ruso|russe",
    "ar": r"arabic|arabe",
    "zh": r"chinese|chino|chinois|mandarin",
    "ja": r"japanese|japones",
    "sv": r"swedish|sueco",
    "da": r"danish|danes",
    "fi": r"finnish|finlandes",
    "cs": r"czech|checo",
    "ro": r"romanian|rumano",
    "bg": r"bulgarian|bulgaro",
    "hu": r"hungarian|hungaro",
    "hr": r"croatian|croata",
    "sk": r"slovak|eslovaco",
    "sl": r"slovenian|esloveno",
    "lt": r"lithuanian|lituano",
    "lv": r"latvian|leton",
    "et": r"estonian|estonio",
    "mt": r"maltese|maltes",
    "ga": r"irish|irlandes",
}
_LANG_RE = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in _LANG_PATTERNS.items()}

_REQ_CUE = re.compile(
    r"(language|lengua|idioma|llengua|langue|fluen|knowledge|conocimiento|coneixement|command|proficien|native|"
    r"mother tongue|materna|level|nivel|nivell|\b[abc][12]\b|required|requerid|obligatori|imprescindible|exigid|"
    r"necessar|essential|se requiere|es requereix|speak|hablad|written|escrit|oral|mastery|dominio|domini|"
    r"excellent|thorough|satisfactory|working)",
    re.I,
)
_OPT_CUE = re.compile(
    r"(valued|a plus|an asset|asset|advantage|desirable|nice to have|valorable|valorad|es valorara|se valorara|"
    r"valorar|ventaja|preferably|preferible|optional|opcional|appreciated|puntua|punctuat|puntuacio|merit|"
    r"will be considered|sera valorat|bonus)",
    re.I,
)
_ALT_LINK = re.compile(r"^\s*(?:or|o|ou|u|/|\||and/or|y/o|o bien|o be|or the other)\s*$", re.I)


# fin de frase: punto (salvo el decimal/millar "1.300"), ; ! ? o salto de línea
_SENT = r"(?<!\d)\.|\.(?!\d)|[;!?\n]"


def _bounds(t: str, s: int, e: int, sep: str) -> str:
    """Fragmento de `t` que rodea [s,e) hasta el separador más cercano a cada lado."""
    left = 0
    for m in re.finditer(sep, t[:s]):
        left = m.end()
    m2 = re.search(sep, t[e:])
    right = e + m2.start() if m2 else len(t)
    return t[left:right]


def language_check(text: str) -> tuple[list[str], str | None]:
    """Devuelve (idiomas_permitidos_mencionados, motivo_de_descarte|None).

    Se descarta solo si se exige un idioma distinto de es/ca/en que no sea
    alternativa ("English or French or German") ni opcional ("French is an asset").
    """
    t = fold(text)
    mentions: list[tuple[int, int, str]] = []
    for lang, rx in _LANG_RE.items():
        for m in rx.finditer(t):
            mentions.append((m.start(), m.end(), lang))
    mentions.sort()
    allowed = sorted({l for _, _, l in mentions if l in ALLOWED_LANGS})

    # cadenas de idiomas unidas solo por "or": basta con que uno sea permitido
    alt_ok: set[tuple[int, int]] = set()
    groups: list[list[tuple[int, int, str]]] = []
    cur: list[tuple[int, int, str]] = []
    for mt in mentions:
        if cur and mt[0] - cur[-1][1] <= 20 and _ALT_LINK.match(t[cur[-1][1]:mt[0]]):
            cur.append(mt)
        else:
            if cur:
                groups.append(cur)
            cur = [mt]
    if cur:
        groups.append(cur)
    for g in groups:
        if len(g) > 1 and any(l in ALLOWED_LANGS for _, _, l in g):
            alt_ok.update((s, e) for s, e, _ in g)

    for s, e, lang in mentions:
        if lang in ALLOWED_LANGS or (s, e) in alt_ok:
            continue
        sent = _bounds(t, s, e, _SENT)
        if not _REQ_CUE.search(sent):
            continue  # "French Republic", "Italian museum"... no es un requisito
        clause = _bounds(t, s, e, r"[.;!?\n,]|\b(?:but|while|whereas|pero|mientras|per[oò])\b")
        if _OPT_CUE.search(clause):
            continue
        return allowed, lang
    return allowed, None


# --------------------------------------------------------------------------- #
# Remuneración
# --------------------------------------------------------------------------- #

_UNPAID = re.compile(
    r"\b(unpaid|non[- ]paid|not paid|are not paid|no remunerad\w*|sin remuneracion|sense remuneracio|"
    r"no retribuid\w*|sin retribucion|non remunerat\w*|without (?:any )?(?:remuneration|payment|stipend|compensation)|"
    r"does not remunerate|do not remunerate|not remunerated|no estipendio|without pay)\b",
    re.I,
)
_PAID_WORDS = re.compile(
    r"\b(stipend|salary|monthly allowance|remunerad\w*|retribuid\w*|retribucion|remuneracion|dotacion|dotada|dotat\w*|"
    r"paid|grant of|bruto\w*|gross|per month|monthly|al mes|mensual\w*|ayuda economica|ajuda economica|"
    r"financial support|bursary|bolsa de estudio|compensation)\b",
    re.I,
)
_AMOUNT = re.compile(
    r"((?:\d{1,3}(?:[.,\s]\d{3})+|\d+)(?:[.,]\d{1,2})?\s?(?:€|eur\b|euros?\b|chf\b|usd\b|\$|gbp\b|£)"
    r"(?:\s?(?:brutos?|gross|net|netos?|mensuals?|monthly|/\s?(?:mes|month|h|hora|hour)|per (?:month|hour)|al mes|por hora|a l'hora|bruts))?)"
    r"|((?:€|eur\b|chf\b|usd\b|\$|£)\s?\d[\d.,]*)",
    re.I,
)
_PAY_CUE = re.compile(
    r"(stipend|salary|allowance|beca|ayuda|ajuda|remuner|retribu|dotaci|dotat|bruto|gross|month|mes\b|mensual|"
    r"paid|pay\b|grant|bursary|compensation|import|cuantia|quantia|amount)",
    re.I,
)
_PAY_STRONG = re.compile(
    r"(stipend|salary|beca\b|bolsa de|monthly (?:allowance|grant|stipend)|per month|al mes|mensual|bruto|gross|dotaci|dotat|remuner|retribu)",
    re.I,
)
_PAY_EXCL = re.compile(
    r"(voucher|ticket|lunch|meal|comida|dinner|transport|travel|viaje|accommodation|alojamiento|housing|hotel|"
    r"tasa|fee|coste|cost|reembols|reimburs|dieta|insurance|seguro|relocation|visa)",
    re.I,
)


def pay_status(text: str) -> tuple[str, str | None]:
    """('si'|'no'|'desconocida', importe_o_None). 'no' solo si es claramente no remunerada.

    Si dice "unpaid" pero aparece un importe junto a una palabra de pago fuerte (stipend, beca…)
    y no es un gasto (viaje, comida…), queda 'desconocida' para que lo compruebe una persona.
    """
    t = fold(text)
    unpaid = bool(_UNPAID.search(t))
    amount = None
    contradictory = None
    for m in _AMOUNT.finditer(t):
        ctx = t[max(0, m.start() - 90): m.end() + 90]
        if amount is None and _PAY_CUE.search(ctx):
            amount = clean(text[m.start(): m.end()])
        if unpaid and contradictory is None:
            sent = _bounds(t, m.start(), m.end(), _SENT)
            if _PAY_STRONG.search(sent) and not _PAY_EXCL.search(sent):
                contradictory = clean(text[m.start(): m.end()])
    if unpaid:
        return ("desconocida", contradictory) if contradictory else ("no", None)
    if amount:
        return "si", amount
    if _PAID_WORDS.search(t):
        return "si", None
    return "desconocida", None


# --------------------------------------------------------------------------- #
# Elegibilidad: ¿admite estudiantes sin el título terminado?
# --------------------------------------------------------------------------- #

_STUDENT_POS = re.compile(
    r"(ultimo curso|ultimo ano|ultim curs|final[- ]year|last year of|en condiciones de obtener|en condicions d'obtenir|"
    r"en situacion de obtener|pendiente de obtener|estar matriculad|estar matriculat|matriculad[oa]s? en|matriculat|"
    r"matriculated|enrolled|currently (?:studying|pursuing|enrolled)|pursuing|cursando|cursant|"
    r"estudiantes? de (?:grado|ultimo|tercer|cuarto)|estudiants? de (?:grau|darrer|ultim)|"
    r"(?:3rd|third|3er|tercer|tercero) (?:year|curso|any)|cuarto curso|haber superado|haver superat|"
    r"\d+\s*ects (?:superad|passed|completed)|undergraduate students?|students? status|still studying|about to graduate|"
    r"expected to graduate|proximo a titularse|pendiente de finalizar|current students?|degree students?|"
    r"alumn[oe]s?|alumnes|university students?|estudiantes universitari|estudiants universitari|\bstudents? (?:in|of|at|who)\b|"
    r"open to (?:\w+ ){0,3}students?|\bstudents? (?:or|and)\b|\b(?:or|and) students?\b|"
    r"(?:estudiantes?|estudiants?) (?:o|y|i) |dirigid\w+ a (?:\w+ ){0,3}estudiantes?|para estudiantes|per a estudiants)",
    re.I,
)
_TITLE_REQ = re.compile(
    r"(estar en posesion|posesion del titulo|estar en possessio|possessio del titol|(?:estar|ser|sea|esten|siendo) titulad[oa]s?|recien titulad|titulad[oa]s? (?:en|por|universitari|superior)|titulacio obtinguda|"
    r"licenciad|haber (?:finalizado|terminado|obtenido|completado|cursado)|haver (?:finalitzat|acabat|obtingut)|"
    r"have (?:completed|obtained|graduated)|having (?:completed|obtained|graduated)|has (?:completed|obtained)|"
    r"hold(?:ing)? a (?:university |bachelor|first|master)|possess(?:ing)? a|"
    r"completed (?:a |an |your )?(?:bachelor|university|undergraduate|first[- ]cycle|degree)|"
    r"(?:bachelor|university|undergraduate|first[- ]cycle) degree (?:completed|obtained)|"
    r"recent graduates?|recien graduad|recent(?:ly)? graduated|graduates? (?:of|from|in)\b|graduated (?:from|in)|"
    r"degree holders?|diploma obtained|degree already|master'?s degree|postgraduate|\bphd\b|doctora|"
    r"\bposeer|\bposseir|\btener (?:el )?titulo|\bdisponer del titulo|\bcontar con (?:el )?titulo|\bser titulad|"
    r"at the (?:closing|deadline)|on the closing date)",
    re.I,
)


def student_eligibility(text: str) -> str:
    """'si' | 'no' | 'verificar' (heurística; 'no' solo si exige título y nada indica lo contrario)."""
    t = fold(text)
    pos = bool(_STUDENT_POS.search(t))
    neg = bool(_TITLE_REQ.search(t))
    if pos and not neg:
        return "si"
    if neg and not pos:
        return "no"
    return "verificar"


# --------------------------------------------------------------------------- #
# Tipo de oferta y ámbito profesional
# --------------------------------------------------------------------------- #

_TIPO_RX = [
    ("traineeship", re.compile(r"\b(traineeships?|trainees?|stagiaires?)\b", re.I)),
    ("internship", re.compile(r"\b(internships?|interns?)\b", re.I)),
    (
        "practicas",
        re.compile(
            r"(?<!buenas )(?<!bones )(?<!best )(?<!good )\b(practicas?|practicum|practiques|practicant\w*|stages?|"
            r"work placements?|placements?|becari\w*|aprendiz\w*)\b",
            re.I,
        ),
    ),
    (
        "beca",
        re.compile(
            r"\b(becas?|beques?|ayudas? (?:de|para) (?:formacion|practicas|colaboracion)|(?<!digital )(?<!open )(?<!academic )scholarships?(?! librarian| communication)|"
            r"studentships?|fellowships?|bursar(?:y|ies)|grants? for students?|plazas? de formacion|"
            r"programa de formacion|programa de formacio)\b",
            re.I,
        ),
    ),
]

TIPO_LABEL = {
    "practicas": "Prácticas",
    "beca": "Beca",
    "traineeship": "Traineeship",
    "internship": "Internship",
}

_TITLE_EXCLUDE = re.compile(
    r"\b(postdoc\w*|post-doc\w*|phd|ph\.d|doctoral|doctorat\w*|predoctoral|"
    r"(?:assistant|associate|full) professor|senior|head of|chief (?:of|officer)|"
    r"permanent (?:position|contract|staff|post)|contract agent|temporary agent|fixed[- ]term)\b",
    re.I,
)


def detect_tipo(title: str, text: str = "") -> str | None:
    """Tipo según el título; si el título no basta, mira el comienzo del texto."""
    t = fold(title)
    if _TITLE_EXCLUDE.search(t):
        return None
    for tipo, rx in _TIPO_RX:
        if rx.search(t):
            return tipo
    head = fold(text)[:400]
    if head:
        for tipo, rx in _TIPO_RX:
            if tipo in ("traineeship", "internship", "practicas") and rx.search(head):
                return tipo
    return None


AMBITOS = {
    "Archivos": r"archiv\w*|arxiu\w*|arxiv\w*|archives?|archivist\w*|fondos? documental\w*|records? (?:and information )?management|records? officer|special collections?|information governance|gobernanza de la informacion",
    "Bibliotecas": r"bibliotec\w*|library|libraries|librarian\w*|digital librar\w*|reading room",
    "Documentación": r"documentaci\w*|documentalist\w*|documentation|gestion documental|gestio documental|document management|documentary|digital asset management|content curation",
    "Datos": (
        r"data (?:management|governance|steward\w*|curation|curator\w*|quality|manager|analyst|librarian|protection|catalog\w*|asset\w*)|"
        r"gestion de datos|gestio de dades|gobernanza|governanca|gouvernance|datos abiertos|dades obertes|open data|master data|"
        r"bases? de datos|bases? de dades|big data|data science|ciencia de datos|ciencia de dades|datos? de investigacion|dades de recerca|"
        r"research data|proteccion de datos|protecció de dades|proteccio de dades|data protection|data engineer\w*|data repositor\w*|data stewardship|data literacy|"
        r"estadistic\w*|statistic\w*"
    ),
    "Metadatos y catalogación": r"metadat\w*|metadata|catalogu?\w*|bibliographic\w*|bibliografi\w*|catalogacio\w*|taxonom\w*|ontolog\w*|thesaur\w*|linked data|semantic\w*|knowledge graph|vocabular\w*|indexaci\w*|indexing",
    "Preservación digital": r"digital preservation|preservacion digital|preservacio digital|digitali[sz]ation|digitalizacion|digitalitzacio|conservacion digital|digital curation|digital archiv\w*",
    "Repositorios y ciencia abierta": r"repositor\w*|open science|ciencia abierta|ciencia oberta|open access|acceso abierto|acces obert|\bFAIR\b|scholarly communication|bibliometr\w*|cientometr\w*|\bCRIS\b|research information|recolecta",
    "Información y conocimiento": r"information (?:management|science|specialist|officer|services)|gestion de la informacion|gestio de la informacio|knowledge management|gestion del conocimiento|gestio del coneixement|content management|gestion de contenidos|gestio de continguts|digital content|information professional|infodemic|vigilancia tecnologica|competitive intelligence",
    "Patrimonio y museos": r"museu\w*|museo\w*|museum\w*|patrimoni\w*|heritage|cultural collections?|colecciones|colleccions|collections? (?:management|care)",
}
_AMBITO_RX = {k: re.compile(rf"(?<![A-Za-z])(?:{v})", re.I) for k, v in AMBITOS.items()}


def detect_ambitos(text: str) -> list[str]:
    t = fold(text)
    return [name for name, rx in _AMBITO_RX.items() if rx.search(t)]


_CAT_RX = re.compile(
    r"\b(catalunya|cataluna|catalonia|barcelona|girona|lleida|tarragona|(?<!banco )(?<!banc )sabadell|terrassa|badalona|bellaterra|"
    r"cerdanyola|sant cugat|manresa|vic|reus|mataro|granollers|vilanova i la geltru|castelldefels)\b",
    re.I,
)


def mentions_catalonia(text: str) -> bool:
    return bool(_CAT_RX.search(fold(text)))


# --------------------------------------------------------------------------- #
# Misc
# --------------------------------------------------------------------------- #


def trim(text: str, n: int = 320) -> str:
    text = clean(text)
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0]
    return cut + "…"
