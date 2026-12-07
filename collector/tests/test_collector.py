# -*- coding: utf-8 -*-
import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import collect  # noqa: E402
from adapters import FetchError, parse_boe_sumario, reconocida  # noqa: E402
from textutils import (  # noqa: E402
    add_business_days,
    dates_in,
    detect_ambitos,
    detect_tipo,
    extract_deadline,
    language_check,
    pay_status,
    plazo_from_publication,
    student_eligibility,
)

HOY = date(2026, 12, 4)


# ------------------------------- fechas ----------------------------------- #
@pytest.mark.parametrize(
    "texto,esperado",
    [
        ("Application deadline: 15 March 2027", date(2027, 3, 15)),
        ("Plazo de presentación: hasta el 31 de enero de 2027.", date(2027, 1, 31)),
        ("Termini de presentació: fins al 3 d'octubre de 2027", date(2027, 10, 3)),
        ("Deadline 31/01/2027", date(2027, 1, 31)),
        ("Closing date: 2027-02-10", date(2027, 2, 10)),
        ("Solicitudes del 29/5/2027 al 17/6/2027. Plazo: del 29/5/2027 al 17/6/2027", date(2027, 6, 17)),
        ("Application period: from 1 March 2027 to 15 April 2027", date(2027, 4, 15)),
        ("Deadline: March 5, 2027. Start date: 1 September 2027", date(2027, 3, 5)),
    ],
)
def test_deadline(texto, esperado):
    assert extract_deadline(texto, HOY) == esperado


def test_deadline_sin_palabra_clave_no_inventa():
    assert extract_deadline("Las prácticas empiezan el 1 de septiembre de 2027.", HOY) is None


def test_deadline_elige_la_proxima_vigente():
    t = "Deadline: 15 October 2026. Second call deadline: 20 February 2027."
    assert extract_deadline(t, HOY) == date(2027, 2, 20)


def test_deadline_todas_pasadas_devuelve_la_mas_reciente():
    t = "Deadline 1 March 2026 and deadline 1 October 2026"
    assert extract_deadline(t, HOY) == date(2026, 10, 1)


def test_dates_in_ignora_importes():
    assert dates_in("Beca de 1.572,16 € al mes") == []


def test_dias_habiles_excluye_fines_de_semana_y_festivos():
    # viernes 4-12-2026: lun 7 (1), mar 8 festivo (Inmaculada), mié 9 (2), jue 10 (3)
    assert add_business_days(date(2026, 12, 4), 3) == date(2026, 12, 10)


def test_plazo_en_dias_desde_publicacion():
    t = "El plazo de presentación de solicitudes será de quince días hábiles a contar desde el día siguiente a la publicación."
    fl, aprox = plazo_from_publication(t, date(2026, 9, 9))
    assert aprox is True and fl is not None and fl > date(2026, 9, 25)


def test_plazo_fecha_explicita_tiene_prioridad():
    t = "El plazo de presentación finalizará el 29 de octubre de 2026."
    assert plazo_from_publication(t, date(2026, 10, 7)) == (date(2026, 10, 29), False)


# ------------------------------- idiomas ---------------------------------- #
def test_ingles_o_frances_es_valido():
    ok, drop = language_check("Excellent knowledge of English or French is required.")
    assert drop is None and "en" in ok


def test_aleman_obligatorio_se_descarta():
    assert language_check("Fluent German is required. English is a plus.")[1] == "de"


def test_idioma_opcional_no_descarta():
    assert language_check("Knowledge of French is an asset.")[1] is None


def test_frances_y_ingles_ambos_exigidos_descarta():
    assert language_check("Fluency in English and French required (C1).")[1] == "fr"


def test_mencion_no_requisito_no_descarta():
    assert language_check("Located near the French Republic's National Library.")[1] is None


def test_catalan_y_castellano_ok():
    ok, drop = language_check("Es requereix nivell C1 de català i castellà.")
    assert drop is None and set(ok) == {"es", "ca"}


# ------------------------------ remuneración ------------------------------ #
def test_no_remunerada():
    assert pay_status("United Nations interns are not paid.")[0] == "no"
    assert pay_status("UNESCO does not remunerate interns.")[0] == "no"


def test_remunerada_con_importe():
    est, imp = pay_status("Beca de 1.300 € brutos al mes durante 12 meses")
    assert est == "si" and "1.300" in imp


def test_importe_sin_contexto_de_pago_no_cuenta():
    assert pay_status("The institute has a budget of 5 million €")[0] == "desconocida"


def test_no_remunerada_con_ayuda_de_viaje_sigue_siendo_no_remunerada():
    assert pay_status("Unpaid internship; a travel allowance of 500 CHF may be granted")[0] == "no"


def test_unpaid_pero_con_stipend_queda_para_comprobar():
    assert pay_status("Unpaid internship. However, a monthly stipend of 500 € is provided.")[0] == "desconocida"


# ------------------------------ elegibilidad ------------------------------ #
def test_senado_exige_titulo():
    t = "Estar en posesión del título de Diplomatura o Grado en Información y Documentación el día que expire el plazo."
    assert student_eligibility(t) == "no"


def test_ine_admite_quien_pueda_obtener_el_grado():
    t = "Estar en condiciones de obtener el título de grado antes de la concesión."
    assert student_eligibility(t) == "si"


def test_ultimo_curso():
    assert student_eligibility("Open to students in their final year of a bachelor's programme") == "si"


def test_ambiguo_es_verificar():
    assert student_eligibility("Students or recent graduates may apply.") == "verificar"
    assert student_eligibility("Prácticas en el archivo.") == "verificar"


def test_pursuing_degree_no_se_descarta():
    assert student_eligibility("Candidates must be currently pursuing a university degree") != "no"


# ----------------------------- tipo y ámbito ------------------------------ #
def test_tipos():
    assert detect_tipo("Traineeship in the Library") == "traineeship"
    assert detect_tipo("Internship – Data Governance") == "internship"
    assert detect_tipo("Beca de formación en archivística") == "beca"
    assert detect_tipo("Pràctiques a l'Arxiu Municipal") == "practicas"
    assert detect_tipo("Senior Data Manager") is None
    assert detect_tipo("Postdoctoral fellowship in metadata") is None


def test_ambitos():
    a = detect_ambitos("Research Data Manager: FAIR metadata and digital preservation in the repository")
    assert {"Datos", "Metadatos y catalogación", "Preservación digital", "Repositorios y ciencia abierta"} <= set(a)
    assert detect_ambitos("Beca de biblioteconomía y archivo") == ["Archivos", "Bibliotecas"]
    assert detect_ambitos("Prácticas de cocina") == []


# --------------------------------- BOE ------------------------------------ #
BOE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sumario><diario numero="1"><seccion num="2A" nombre="II. Autoridades y personal - A. Nombramientos">
<departamento nombre="SENADO"><epigrafe nombre="x"><item><identificador>BOE-A-0</identificador><titulo>Oposiciones beca</titulo></item></epigrafe></departamento></seccion>
<seccion num="3" nombre="III. Otras disposiciones">
<departamento nombre="CORTES GENERALES"><epigrafe nombre="Becas">
<item><identificador>BOE-A-2026-1</identificador><titulo>Resolución por la que se convocan becas de formación archivística, documental y bibliotecaria en el Senado.</titulo>
<url_pdf>https://www.boe.es/a.pdf</url_pdf><url_html>https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-1</url_html><url_xml>https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-1</url_xml></item>
</epigrafe></departamento></seccion>
<seccion num="5B" nombre="V. Anuncios - B. Otros anuncios oficiales">
<departamento nombre="UNIVERSIDADES"><epigrafe nombre="e"><item><identificador>BOE-B-2026-2</identificador><titulo>Extracto de becas de colaboración</titulo>
<url_html>https://www.boe.es/diario_boe/txt.php?id=BOE-B-2026-2</url_html></item></epigrafe></departamento></seccion>
</diario></sumario>"""


def test_parse_boe_sumario_solo_secciones_utiles():
    items = parse_boe_sumario(BOE_XML.encode())
    assert [i["id"] for i in items] == ["BOE-A-2026-1", "BOE-B-2026-2"]
    assert items[0]["dept"] == "CORTES GENERALES"


def test_reconocida():
    assert reconocida("CORTES GENERALES", "becas del Senado") == "Senado"
    assert reconocida("UNIVERSIDADES", "Universidad de Murcia") is None


# ---------------------------- orquestación -------------------------------- #
class FakeResp:
    def __init__(self, content=b"", text="", status=200):
        self.content = content or text.encode()
        self.text = text or content.decode("utf-8", "ignore")
        self.status_code = status

    def json(self):
        return json.loads(self.text)


class FakeHttp:
    """Responde según una tabla url->(texto|Exception)."""

    def __init__(self, table):
        self.table = table
        self.calls = []

    def _find(self, url):
        for k, v in self.table.items():
            if k in url:
                return v
        raise FetchError("HTTP 404")

    def get(self, url, *, headers=None, params=None, robots=True, allow_404=False, max_bytes=None):
        self.calls.append(url)
        try:
            v = self._find(url)
        except FetchError:
            if allow_404:
                return None
            raise
        if isinstance(v, Exception):
            if allow_404 and "404" in str(v):
                return None
            raise v
        return FakeResp(text=v)


def cfg(*sources):
    return {"automaticas": list(sources), "manuales": []}


HTML_LIST = """<html><body><main>
<a href="/o/1">Internship in Research Data Management (FAIR metadata)</a>
<a href="/o/2">Traineeship – Cooking and Catering</a>
<a href="/o/3">Unpaid Internship in the Library</a>
<a href="/o/4">Internship in the Archives (German required)</a>
<a href="/o/5">Beca de archivo para titulados</a>
<a href="/o/6">Internship in digital preservation – caducada</a>
<a href="/o/7">Internship in cataloguing</a>
<a href="/o/8">Contacto de la oficina de prensa</a>
</main></body></html>"""

DET = {
    "/o/1": "<main>Stipend of 1.200 € per month. Deadline: 20 January 2027. English required. Open to students in their final year.</main>",
    "/o/2": "<main>Deadline: 20 January 2027. Stipend 1000 € monthly.</main>",
    "/o/3": "<main>This internship is unpaid. Deadline: 20 January 2027.</main>",
    "/o/4": "<main>German is required and English. Stipend 900 € per month. Deadline 5 February 2027.</main>",
    "/o/5": "<main>Estar en posesión del título de grado. Dotación 1.100 € brutos al mes. Plazo hasta el 3 de febrero de 2027.</main>",
    "/o/6": "<main>Stipend of 1000 € per month. Deadline: 1 October 2026. Students welcome.</main>",
    "/o/7": "<main>Monthly allowance of 800 €. Open to students. Rolling basis.</main>",
}


def html_http():
    t = {"example.org/list": HTML_LIST}
    t.update({f"example.org{k}": v for k, v in DET.items()})
    return FakeHttp(t)


SRC_HTML = {"id": "ejemplo", "nombre": "Ejemplo", "institucion": "Institución X", "ubicacion": "internacional", "tipo": "html", "url": "https://example.org/list"}


def run_one(src, http, prev=None, prev_estado=None, today=HOY):
    prev = dict(prev or {})
    if prev.get("ofertas"):
        prev.setdefault("reglas", collect.REGLAS_VERSION)  # como si vinieran de una ejecución con las reglas actuales
    return collect.run(cfg(src), prev, prev_estado or {}, http, today)


def test_flujo_html_aplica_todas_las_reglas():
    ofertas, st = run_one(SRC_HTML, html_http())
    titulos = {o["titulo"] for o in ofertas}
    assert titulos == {
        "Internship in Research Data Management (FAIR metadata)",
        "Internship in cataloguing",
    }
    d = st[0]["descartadas"]
    assert d["ambito"] >= 1  # cocina, contacto
    assert d["no_remunerada"] == 1
    assert d["idioma"] == 1
    assert d["exige_titulo"] == 1
    assert d["caducada"] == 1
    o1 = next(o for o in ofertas if "FAIR" in o["titulo"])
    assert o1["fecha_limite"] == "2027-01-20" and o1["remunerada"] == "si" and "1.200" in o1["importe"]
    assert o1["admite_estudiantes"] == "si" and o1["ubicacion"] == "internacional"
    o7 = next(o for o in ofertas if "cataloguing" in o["titulo"])
    assert o7["fecha_limite"] is None and o7["fecha_estado"] == "abierta"
    assert st[0]["estado"] == "ok" and st[0]["fallos_consecutivos"] == 0


def test_ordenadas_por_fecha_con_sin_fecha_al_final():
    ofertas, _ = run_one(SRC_HTML, html_http())
    assert [o["fecha_limite"] for o in ofertas] == ["2027-01-20", None]


def test_fuente_que_falla_conserva_ofertas_y_cuenta_fallos():
    ofertas, st = run_one(SRC_HTML, html_http())
    prev = {"ofertas": ofertas}
    prev_estado = {"fuentes": st}
    caida = FakeHttp({"example.org/list": FetchError("HTTP 503")})
    ofertas2, st2 = run_one(SRC_HTML, caida, prev, prev_estado)
    assert {o["id"] for o in ofertas2} == {o["id"] for o in ofertas}
    assert st2[0]["estado"] == "error" and st2[0]["fallos_consecutivos"] == 1 and "503" in st2[0]["error"]
    _, st3 = run_one(SRC_HTML, caida, {"ofertas": ofertas2}, {"fuentes": st2})
    assert st3[0]["fallos_consecutivos"] == 2
    assert st3[0]["ultimo_ok"] == st[0]["ultimo_ok"]


def test_pagina_sin_enlaces_no_borra_lo_anterior():
    ofertas, st = run_one(SRC_HTML, html_http())
    vacia = FakeHttp({"example.org/list": "<html><body>nada</body></html>"})
    ofertas2, st2 = run_one(SRC_HTML, vacia, {"ofertas": ofertas}, {"fuentes": st})
    assert len(ofertas2) == len(ofertas)
    assert st2[0]["estado"] == "sin_resultados" and st2[0]["fallos_consecutivos"] == 1


def test_oferta_retirada_de_la_fuente_desaparece():
    ofertas, st = run_one(SRC_HTML, html_http())
    sin_o1 = HTML_LIST.replace('<a href="/o/1">Internship in Research Data Management (FAIR metadata)</a>', "")
    http = html_http()
    http.table["example.org/list"] = sin_o1
    ofertas2, _ = run_one(SRC_HTML, http, {"ofertas": ofertas}, {"fuentes": st})
    assert [o["titulo"] for o in ofertas2] == ["Internship in cataloguing"]


def test_caducan_con_el_paso_de_los_dias_y_conservan_primera_vez():
    ofertas, st = run_one(SRC_HTML, html_http())
    manana = date(2027, 1, 21)  # un día después del cierre de la oferta 1
    http = html_http()
    ofertas2, _ = run_one(SRC_HTML, http, {"ofertas": ofertas}, {"fuentes": st}, today=manana)
    # la oferta con plazo ha caducado y la que no tiene fecha lleva más de 45 días desde que se vio por primera vez
    assert ofertas2 == []
    pronto = date(2026, 12, 20)
    ofertas3, _ = run_one(SRC_HTML, html_http(), {"ofertas": ofertas}, {"fuentes": st}, today=pronto)
    assert {o["titulo"] for o in ofertas3} >= {"Internship in cataloguing"}
    sin_fecha = [o for o in ofertas3 if o["titulo"] == "Internship in cataloguing"][0]
    assert sin_fecha["primera_vez"] == HOY.isoformat() and sin_fecha["ultima_vez"] == pronto.isoformat()


def test_ultimo_dia_de_plazo_sigue_vigente():
    ofertas, _ = run_one(SRC_HTML, html_http(), today=date(2027, 1, 20))
    assert any(o["fecha_limite"] == "2027-01-20" for o in ofertas)


def test_requiere_fecha_descarta_sin_fecha():
    src = {**SRC_HTML, "requiere_fecha": True}
    http = html_http()
    http.table["example.org/o/7"] = "<main>Monthly allowance of 800 €. Open to students.</main>"  # sin fecha ni "rolling"
    ofertas, st = run_one(src, http)
    assert [o["titulo"] for o in ofertas] == ["Internship in Research Data Management (FAIR metadata)"]
    assert st[0]["descartadas"]["sin_fecha"] == 1


def test_boe_extrae_recorta_y_calcula_plazo():
    cuerpo = (
        "<documento><texto><p>Se convocan becas de formación archivística. Dotación de 1.300 euros brutos mensuales. "
        "Podrán participar quienes estén en condiciones de obtener el título de grado. "
        "El plazo de presentación de solicitudes será de veinte días hábiles desde el día siguiente al de publicación.</p></texto></documento>"
    )
    http = FakeHttp({
        "sumario/20261204": BOE_XML,
        "xml.php?id=BOE-A-2026-1": cuerpo,
        "xml.php?id=BOE-B-2026-2": "<documento><texto>x</texto></documento>",
        "sumario/": FetchError("HTTP 404"),
    })
    src = {"id": "boe", "nombre": "BOE", "institucion": "BOE", "ubicacion": "espana", "tipo": "boe",
           "url": "https://www.boe.es/", "dias_primera_vez": 0}
    ofertas, st = run_one(src, http)
    assert len(ofertas) == 1
    o = ofertas[0]
    assert o["institucion"] == "Senado"
    assert o["fecha_aprox"] is True and o["fecha_limite"] > "2026-12-20"
    assert o["remunerada"] == "si" and "1.300" in o["importe"]
    assert o["admite_estudiantes"] == "si"
    assert st[0]["ultimo_dia_leido"] == "2026-12-04" and st[0]["estado"] == "ok"
    # no reconocida y sin Cataluña: descartada
    assert st[0]["descartadas"].get("ambito", 0) + st[0]["descartadas"].get("no_reconocida", 0) >= 1


def test_boe_acumula_entre_ejecuciones():
    cuerpo = "<documento><texto>Becas archivo Senado. Plazo hasta el 20 de enero de 2027. Estudiantes de último curso.</texto></documento>"
    http = FakeHttp({"sumario/20261204": BOE_XML, "xml.php?id=BOE-A-2026-1": cuerpo,
                     "xml.php?id=BOE-B-2026-2": "<documento><texto>x</texto></documento>"})
    src = {"id": "boe", "nombre": "BOE", "institucion": "BOE", "ubicacion": "espana", "tipo": "boe", "url": "https://www.boe.es/", "dias_primera_vez": 2}
    ofertas, st = run_one(src, http)
    # al día siguiente el BOE no trae nada nuevo (404): la oferta se mantiene
    vacio = FakeHttp({"sumario/": FetchError("HTTP 404")})
    # el sumario de "hoy" aún no existe (404): se conserva la oferta y NO se da el día por leído
    ofertas2, st2 = run_one(src, vacio, {"ofertas": ofertas}, {"fuentes": st}, today=date(2026, 12, 5))
    assert len(ofertas2) == 1 and st2[0]["ultimo_dia_leido"] == "2026-12-04"
    # dos días después: el 5 (pasado, sin BOE) se salta; el 6 (hoy) vuelve a esperarse
    ofertas3, st3 = run_one(src, vacio, {"ofertas": ofertas2}, {"fuentes": st2}, today=date(2026, 12, 6))
    assert len(ofertas3) == 1 and st3[0]["ultimo_dia_leido"] == "2026-12-05"


def test_boe_sin_fecha_caduca_a_los_60_dias():
    cuerpo = "<documento><texto>Becas archivo del Senado para estudiantes de último curso.</texto></documento>"
    http = FakeHttp({"sumario/20261204": BOE_XML, "xml.php?id=BOE-A-2026-1": cuerpo,
                     "xml.php?id=BOE-B-2026-2": "<documento><texto>x</texto></documento>"})
    src = {"id": "boe", "nombre": "BOE", "institucion": "BOE", "ubicacion": "espana", "tipo": "boe", "url": "https://www.boe.es/", "dias_primera_vez": 0}
    ofertas, st = run_one(src, http)
    assert len(ofertas) == 1 and ofertas[0]["fecha_estado"] == "no_detectada"
    vacio = FakeHttp({"sumario/": FetchError("HTTP 404")})
    viejas, _ = run_one(src, vacio, {"ofertas": ofertas}, {"fuentes": st}, today=date(2027, 2, 15))
    assert viejas == []


def test_wp_json_y_xml_y_smartrecruiters():
    wp = json.dumps([
        {"link": "https://ibec.test/p/1", "title": {"rendered": "Internship in data curation"},
         "content": {"rendered": "<p>Stipend 900 € per month. Deadline: 10 March 2027. Students welcome.</p>"}},
        {"link": "https://ibec.test/p/2", "title": {"rendered": "Closed internship in metadata"},
         "content": {"rendered": "<p>Stipend 900 € monthly. Deadline: 10 March 2026.</p>"}},
    ])
    http = FakeHttp({"ibec.test/wp-json": wp})
    src = {"id": "wp", "nombre": "WP", "institucion": "IBEC", "ubicacion": "cataluna", "tipo": "wp_json", "url": "https://ibec.test", "requiere_fecha": True}
    ofertas, _ = run_one(src, http)
    assert [o["titulo"] for o in ofertas] == ["Internship in data curation"]
    assert ofertas[0]["ubicacion"] == "cataluna"

    xml = "<ofertes><oferta><titol>Pràctiques en gestió documental</titol><url>https://feina.test/1</url><poblacio>Girona</poblacio><descripcio>Beca de 600 € al mes. Estudiants de grau. Data límit: 15/02/2027</descripcio></oferta></ofertes>"
    http = FakeHttp({"feina.test/api": xml})
    src = {"id": "fx", "nombre": "FX", "institucion": "SOC", "ubicacion": "cataluna", "tipo": "xml", "url": "https://feina.test/api"}
    ofertas, _ = run_one(src, http)
    assert len(ofertas) == 1 and ofertas[0]["lugar"] == "Girona" and ofertas[0]["fecha_limite"] == "2027-02-15"

    sr_list = json.dumps({"totalFound": 2, "content": [
        {"id": "1", "name": "Administrative Studentship – Library", "ref": "https://api.smartrecruiters.com/v1/companies/X/postings/1", "location": {"city": "Geneva", "country": "ch"}},
        {"id": "2", "name": "Senior Engineer", "ref": "https://api.smartrecruiters.com/v1/companies/X/postings/2", "location": {}},
    ]})
    sr_det = json.dumps({"jobAd": {"sections": {"jobDescription": {"text": "<p>Library digital preservation. Monthly stipend 3.486 CHF. Deadline: 1 March 2027. Students.</p>"}}}})
    http = FakeHttp({"companies/X/postings/1": sr_det, "companies/X/postings?": sr_list, "companies/X/postings": sr_list})
    src = {"id": "sr", "nombre": "SR", "institucion": "CERN", "ubicacion": "internacional", "tipo": "smartrecruiters", "empresa": "X"}
    # el orden en la tabla importa para FakeHttp: la URL de detalle contiene /postings/1
    http.table = {"companies/X/postings/1": sr_det, "companies/X/postings": sr_list}
    ofertas, _ = run_one(src, http)
    assert len(ofertas) == 1 and ofertas[0]["lugar"] == "Geneva, CH" and ofertas[0]["url"].endswith("/X/1")


def test_config_real_es_valida_y_ids_unicos():
    c = collect.load_config(Path(__file__).resolve().parents[1] / "sources.json")
    ids = [s["id"] for s in c["automaticas"]] + [m["id"] for m in c["manuales"]]
    assert len(ids) == len(set(ids)) and len(c["automaticas"]) >= 75


def test_config_invalida(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"automaticas": [{"id": "a", "nombre": "A", "tipo": "html", "institucion": "I", "ubicacion": "mars", "url": "x"}]}))
    with pytest.raises(ValueError):
        collect.load_config(p)


def test_main_escribe_los_json(tmp_path, monkeypatch):
    conf = tmp_path / "s.json"
    conf.write_text(json.dumps({"automaticas": [SRC_HTML], "manuales": []}))
    monkeypatch.setattr(collect, "Http", lambda delay=1.0: html_http())
    rc = collect.main(["--config", str(conf), "--datos", str(tmp_path / "d"), "--hoy", "2026-12-04"])
    assert rc == 0
    o = json.loads((tmp_path / "d" / "ofertas.json").read_text(encoding="utf-8"))
    e = json.loads((tmp_path / "d" / "estado_fuentes.json").read_text(encoding="utf-8"))
    assert o["total"] == 2 and e["resumen"]["fuentes_ok"] == 1 and e["fecha"] == "2026-12-04"
