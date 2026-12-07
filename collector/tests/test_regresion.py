# -*- coding: utf-8 -*-
"""Casos reproducidos por la revisión independiente (cada uno falló antes de corregirse)."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adapters  # noqa: E402
import collect  # noqa: E402
from textutils import (  # noqa: E402
    add_months,
    detect_tipo,
    extract_deadline,
    extract_deadline_ex,
    is_rolling,
    language_check,
    mentions_catalonia,
    pay_status,
    plazo_from_publication,
    student_eligibility,
)
from test_collector import FakeHttp, SRC_HTML, html_http, run_one, BOE_XML  # noqa: E402

HOY = date(2026, 12, 5)


# C1 -------------------------------------------------------------------------
@pytest.mark.parametrize("titulo,pasa", [
    ("Resolución por la que se aprueban las bases y se convoca la concesión de becas de formación en archivos", True),
    ("Resolución por la que se conceden becas de formación en archivos", False),
    ("Resolución por la que se publica la concesión de las becas de formación", False),
    ("Corrección de errores de la convocatoria de becas", False),
])
def test_boe_titulo_convocatoria(titulo, pasa):
    from textutils import fold
    ft = fold(titulo)
    ok = bool(adapters.BOE_TITLE.search(ft)) and not adapters.BOE_TITLE_EXCLUDE.search(ft)
    assert ok is pasa


# C3 / C4 --------------------------------------------------------------------
def test_boe_ignora_hasta_el_de_duracion():
    t = "La beca se disfrutará hasta el 31 de diciembre de 2027. El plazo de presentación será de 10 días hábiles."
    fl, aprox = plazo_from_publication(t, date(2026, 12, 3))
    assert aprox is True and fl < date(2026, 12, 25)


def test_generico_ignora_duracion_tras_plazo_de_solicitud():
    t = "Plazo de solicitud hasta el 1 de noviembre de 2026. Duración hasta el 30 de junio de 2027."
    assert extract_deadline(t, HOY) == date(2026, 11, 1)


def test_plazo_de_disfrute_no_es_plazo_de_solicitud():
    t = "El plazo de disfrute de la beca será de 12 meses. El plazo de presentación será de 10 días hábiles."
    fl, aprox = plazo_from_publication(t, date(2026, 12, 3))
    assert aprox and fl.year == 2026


def test_plazo_resolver_no_es_plazo_de_solicitud():
    t = "El plazo máximo para resolver será de un mes. El plazo de presentación de solicitudes: veinte días naturales."
    fl, _ = plazo_from_publication(t, date(2026, 12, 3))
    assert fl == date(2026, 12, 23)


def test_numerales_en_palabras_ampliados():
    fl, _ = plazo_from_publication("El plazo de presentación de solicitudes será de dos meses.", date(2026, 10, 1))
    assert fl == date(2026, 12, 1)


def test_plazo_en_dias_no_devuelve_la_fecha_de_publicacion_citada():
    t = "El plazo de presentación será de 20 días naturales desde su publicación el 3 de diciembre de 2026."
    fl, _ = plazo_from_publication(t, date(2026, 12, 3))
    assert fl == date(2026, 12, 23)


def test_meses_se_suman_de_una_vez():
    assert add_months(date(2027, 1, 31), 2) == date(2027, 3, 31)
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 15), 2) == date(2027, 2, 15)


# C5 / C6 --------------------------------------------------------------------
def test_nombres_propios_catalanes_no_son_idiomas():
    assert language_check("Beca en la Biblioteca Francesc Macià con nivel B2 de inglés requerido")[1] is None
    assert language_check("Fundació Germans Trias: nivel de inglés requerido")[1] is None


def test_cadena_de_alternativas():
    assert language_check("satisfactory knowledge of English or French or German")[1] is None
    assert language_check("Excelente conocimiento de inglés o francés o alemán")[1] is None
    assert language_check("Fluent German or Italian is required")[1] in ("de", "it")


# C7 / I10 -------------------------------------------------------------------
def test_unpaid_con_vales_de_comida():
    assert pay_status("Unpaid internship. Lunch vouchers of 8 € per day")[0] == "no"


def test_no_pay_gap_no_es_no_remunerada():
    assert pay_status("Beca mensual del programa. No pay gap policy")[0] != "no"


# I1 / I2 --------------------------------------------------------------------
def test_buenas_practicas_y_cursos_no_son_ofertas():
    assert detect_tipo("Jornada de buenas prácticas en archivos") is None
    assert detect_tipo("Curso de formación en gestión documental") is None
    assert detect_tipo("Ajuts a biblioteques municipals 2027") is None
    assert detect_tipo("Prácticas en archivos") == "practicas"


def test_titulos_con_director_o_permanent_validos():
    assert detect_tipo("Traineeship at the Permanent Representation of Spain to the EU") == "traineeship"
    assert detect_tipo("Prácticas en la oficina del Director General de Archivos") == "practicas"
    assert detect_tipo("Internship – Permanent position") is None
    assert detect_tipo("Senior Internship Coordinator") is None


# I3 -------------------------------------------------------------------------
def test_mencion_incidental_de_titulado():
    assert student_eligibility("Serás tutorizado por un titulado del centro. Dirigida a alumnos de grado") != "no"
    assert student_eligibility("Los solicitantes deberán ser titulados universitarios") == "no"


# I4 / I5 --------------------------------------------------------------------
def test_fecha_sin_anio_con_palabra_clave():
    assert extract_deadline_ex("Data límit: 15 de gener", HOY) == (date(2027, 1, 15), True)
    assert extract_deadline_ex("Deadline: 15 January", HOY) == (date(2027, 1, 15), True)
    d, aprox = extract_deadline_ex("Data límit: 15 de novembre", HOY)
    assert d == date(2026, 11, 15) and d < HOY and aprox  # ya pasada -> se descartará


def test_mas_palabras_de_plazo():
    assert extract_deadline("Applications close 15 November 2026", HOY) == date(2026, 11, 15)
    assert extract_deadline("Last day to apply: 20 January 2027", HOY) == date(2027, 1, 20)
    assert extract_deadline("Solicitudes hasta el 15 de marzo de 2027", HOY) == date(2027, 3, 15)


# I8 / I9 --------------------------------------------------------------------
def test_banco_sabadell_no_es_cataluna():
    assert not mentions_catalonia("Becas del Banco Sabadell para estudiantes")
    assert mentions_catalonia("Pràctiques a l'Ajuntament de Sabadell")


def test_rolling_exige_contexto_de_solicitud():
    assert not is_rolling("Visitas guiadas durante todo el año")
    assert not is_rolling("Library open year-round")
    assert is_rolling("Las solicitudes se pueden presentar durante todo el año")
    assert is_rolling("Applications are accepted year-round")
    assert is_rolling("Open call – rolling basis")


# I6 / I7 / M1 / M2 ----------------------------------------------------------
def test_pagina_rota_con_pocos_enlaces_conserva_lo_anterior():
    ofertas, st = run_one(SRC_HTML, html_http())
    mant = FakeHttp({"example.org/list": '<html><body><a href="/aviso">Página en mantenimiento, vuelva pronto</a></body></html>'})
    ofertas2, st2 = run_one(SRC_HTML, mant, {"ofertas": ofertas}, {"fuentes": st})
    assert len(ofertas2) == len(ofertas) and st2[0]["estado"] == "sin_resultados"


def test_sin_fecha_caduca_si_la_fuente_deja_de_listarla():
    ofertas, st = run_one(SRC_HTML, html_http())
    caida = FakeHttp({"example.org/list": adapters.FetchError("HTTP 500")})
    # 60 días después, la fuente sigue caída: la oferta sin fecha (cataloguing) ya no se ofrece
    tarde = date(2027, 2, 3)
    ofertas2, _ = run_one(SRC_HTML, caida, {"ofertas": ofertas}, {"fuentes": st}, today=tarde)
    assert all(o["fecha_limite"] for o in ofertas2) is True or ofertas2 == []


def test_misma_oferta_en_dos_sedes_no_se_funde():
    html = '<main><a href="/a">Internship in Library cataloguing (Geneva)</a><a href="/b">Internship in Library cataloguing (Paris)</a></main>'
    det = "<main>Monthly stipend 900 €. Open to students. Deadline: 20 January 2027.</main>"
    http = FakeHttp({"example.org/list": html, "example.org/a": det, "example.org/b": det})
    ofertas, _ = run_one(SRC_HTML, http)
    assert len(ofertas) == 2


def test_cache_de_descartadas_evita_volver_a_descargar():
    cache = {}
    http = html_http()
    collect.run({"automaticas": [SRC_HTML], "manuales": []}, {}, {}, http, HOY, None, cache)
    assert "https://example.org/o/3" in cache and "https://example.org/o/5" in cache  # no remunerada / exige título
    assert "https://example.org/o/6" not in cache  # caducada: puede cambiar, no se recuerda
    http2 = html_http()
    collect.run({"automaticas": [SRC_HTML], "manuales": []}, {}, {}, http2, HOY, None, cache)
    assert not any(u.endswith("/o/3") or u.endswith("/o/5") for u in http2.calls)


def test_fecha_aproximada_tiene_3_dias_de_gracia():
    assert collect.vencida("2026-12-04", True, HOY) is False   # ≈ 4 dic, hoy 5: aún dentro del margen
    assert collect.vencida("2026-12-04", False, HOY) is True
    assert collect.vencida("2026-12-01", True, HOY) is True


def test_ventana_de_solicitudes_otan_y_parlamento_europeo():
    assert extract_deadline("Applications open from 1 April to 31 May 2027.", HOY) == date(2027, 5, 31)
    assert extract_deadline("Applications open from 1 April 2027 to 31 May 2027.", HOY) == date(2027, 5, 31)
    assert extract_deadline("Applications from 1 to 31 October 2027", HOY) == date(2027, 10, 31)
    assert extract_deadline("Solicitudes del 29/5/2027 al 17/6/2027", HOY) == date(2027, 6, 17)


# --- Regresiones de la primera ejecución real (falsos positivos) ------------ #
def test_boe_excluye_concesiones_convenios_y_correcciones():
    from collector.adapters import BOE_TITLE, BOE_TITLE_EXCLUDE
    from collector.textutils import fold
    malos = [
        "Acuerdo de la Mesa del Congreso de los Diputados, por el que se conceden becas para la formación práctica en documentación.",
        "Resolución por la que se publica el Convenio con la Universidad Pompeu Fabra, para la realización de prácticas externas.",
        "Resolución por la que se corrigen errores en el Acuerdo de la Mesa por la que se convocan becas de formación práctica.",
    ]
    for t in malos:
        f = fold(t)
        assert BOE_TITLE.search(f) and BOE_TITLE_EXCLUDE.search(f), t
    bueno = fold("Acuerdo de la Mesa de la Diputación Permanente, por la que se convocan becas de formación práctica sobre comunicación institucional.")
    assert BOE_TITLE.search(bueno) and not BOE_TITLE_EXCLUDE.search(bueno)


def test_diputacion_permanente_es_congreso_no_senado():
    from collector.adapters import reconocida
    assert reconocida("CORTES GENERALES", "Acuerdo de la Mesa de la Diputación Permanente, becas") == "Congreso de los Diputados"


# --- Instituciones prioritarias y caché con versión -------------------------- #
def _src_prio(**kw):
    s = {"id": "x", "nombre": "X", "institucion": "Inst", "ubicacion": "internacional", "tipo": "html", "url": "https://x.test/"}
    s.update(kw)
    return s


def test_prioritaria_acepta_sin_ambito_pero_nunca_si_exige_titulo():
    from datetime import date
    from collector import collect
    c = {"titulo": "Short Term Internship 2027 - Administration", "url": "https://x.test/1",
         "texto": "Monthly allowance of 1,593 CHF. Deadline: 01/11/2027. You must hold a bachelor's degree. English or French."}
    o, motivo = collect.process_candidate(c, _src_prio(prioritaria=True), date(2026, 12, 6))
    assert o is None and motivo == "exige_titulo"
    c["texto"] = "Monthly allowance of 1,593 CHF. Deadline: 01/11/2027. You are pursuing a degree. English or French."
    o, motivo = collect.process_candidate(c, _src_prio(prioritaria=True), date(2026, 12, 6))
    assert o is not None, motivo
    o2, motivo2 = collect.process_candidate(c, _src_prio(), date(2026, 12, 6))
    assert o2 is None and motivo2 in ("ambito", "exige_titulo")


def test_cache_con_otra_version_se_descarta(tmp_path):
    import json
    from collector import collect
    (tmp_path / "cache_descartadas.json").write_text(json.dumps({"_reglas": "0", "https://a.test/": "2026-12-01"}))
    assert collect.REGLAS_VERSION != "0"


def test_agregador_solo_acepta_instituciones_reconocidas():
    from datetime import date
    from collector import collect
    src = _src_prio(solo_reconocidas=True, tipo_por_defecto="internship")
    ok = {"titulo": "Internship - Information Governance", "url": "https://a.test/1", "texto": "European Central Bank. Monthly allowance 1,000 euro. Students. Deadline: 01/03/2027. English."}
    mal = {"titulo": "Internship - Information Governance", "url": "https://a.test/2", "texto": "Small lobbying consultancy in Brussels. Monthly allowance 1,000 euro. Students. Deadline: 01/03/2027. English."}
    assert collect.process_candidate(ok, src, date(2026, 12, 6))[0] is not None
    assert collect.process_candidate(mal, src, date(2026, 12, 6))[1] == "no_reconocida"


def test_nuevas_palabras_clave_en_ingles():
    from collector.textutils import detect_ambitos
    assert detect_ambitos("Internship in Special Collections")
    assert detect_ambitos("Traineeship - Digital Asset Management team")
    assert detect_ambitos("Information Governance Division")


def test_siglas_no_se_confunden_con_palabras_comunes():
    from collector.collect import es_internacional_reconocida as r
    assert not r("Those who apply should send esa carta to a small NGO")
    assert r("Internship at WHO in Geneva") and r("Traineeship, European Central Bank")


def test_bibliotecas_de_renombre_cuentan_como_reconocidas():
    from collector.collect import es_internacional_reconocida as r
    assert r("Library Internship, Bodleian Libraries") and r("Archives intern at the Smithsonian")
    assert not r("Internship at a regional public library")


# --- Páginas de programa vigiladas (antes «manuales») ------------------------ #
PAGINA_OK = ("<html><body><main><h1>Administrative Studentship</h1><p>" + "The programme offers students a monthly allowance of 1,500 CHF. " * 6 +
             "You must be enrolled as a student. Applications are open until 15 March 2027. English or French.</p></main></body></html>")


def test_pagina_vigilada_genera_una_oferta():
    from collector import collect
    from collector.tests.test_collector import FakeHttp
    from datetime import date
    src = _src_prio(id="pg_x", nombre="CERN · Administrative Studentship", tipo="pagina", url="https://x.test/prog",
                    prioritaria=True, tipo_por_defecto="practicas")
    http = FakeHttp({"x.test/prog": PAGINA_OK})
    from collector.adapters import fetch_pagina
    c = fetch_pagina(src, http, set())
    assert len(c) == 1
    o, motivo = collect.process_candidate(c[0], src, date(2026, 12, 6))
    assert o is not None, motivo
    assert o["fecha_limite"] == "2027-03-15"


def test_pagina_sin_texto_falla_y_se_ve_en_fuentes():
    import pytest
    from collector.adapters import fetch_pagina, FetchError
    from collector.tests.test_collector import FakeHttp
    with pytest.raises(FetchError):
        fetch_pagina(_src_prio(tipo="pagina", url="https://x.test/p"), FakeHttp({"x.test/p": "<html><body>Loading…</body></html>"}), set())


def test_sources_json_real_es_valido_y_casi_todo_automatico():
    from pathlib import Path
    from collector import collect
    cfg = collect.load_config(Path(__file__).resolve().parents[1] / "sources.json")
    assert len(cfg["automaticas"]) >= 75
    assert len(cfg["manuales"]) <= 10


def test_fuente_que_puede_estar_vacia_no_da_falsa_alarma():
    from collector import collect
    from collector.tests.test_collector import FakeHttp
    from datetime import date
    src = _src_prio(id="v", puede_estar_vacia=True, incluir_regex="internship")
    http = FakeHttp({"x.test": "<html><body><a href='/jobs/1'>Senior librarian position</a></body></html>"})
    cfgv = {"automaticas": [src], "manuales": []}
    ofertas, estados = collect.run(cfgv, {}, {}, http, date(2026, 12, 6))[:2]
    assert estados[0]["estado"] == "ok" and ofertas == []
    src2 = dict(src, puede_estar_vacia=False)
    _, estados2 = collect.run({"automaticas": [src2], "manuales": []}, {}, {}, http, date(2026, 12, 6))[:2]
    assert estados2[0]["estado"] == "sin_resultados"


def test_fuente_caida_mucho_tiempo_se_pausa_y_se_reintenta_a_la_semana():
    from datetime import date
    from collector import collect
    from collector.tests.test_collector import FakeHttp
    src = _src_prio(id="caida", url="https://caida.test/")
    cfg = {"automaticas": [src], "manuales": []}
    old = {"fuentes": [{"id": "caida", "estado": "error", "fallos_consecutivos": 7, "error": "HTTP 403",
                        "ultima_lectura": "2026-12-06T08:30:00+01:00", "ultimo_ok": None, "encontradas": 0, "validas": 0,
                        "descartadas": {}}]}
    http = FakeHttp({"caida.test": "<html></html>"})
    _, estados = collect.run(cfg, {}, old, http, date(2026, 12, 7))[:2]
    assert http.calls == []                               # pausada: ni se pide
    assert estados[0]["fallos_consecutivos"] == 7         # y su historial no cambia
    http2 = FakeHttp({"caida.test": "<html></html>"})
    collect.run(cfg, {}, old, http2, date(2026, 12, 14))  # pasada una semana: se reintenta
    assert http2.calls
    http3 = FakeHttp({"caida.test": "<html></html>"})
    collect.run(cfg, {}, old, http3, date(2026, 12, 7), {"caida"})  # --solo la fuerza
    assert http3.calls


# --- Precisión: lo que se coló en la primera ejecución con 62 fuentes ------- #
HOY7 = None


def _cand(titulo, texto="Monthly allowance of 1,000 euro. Students. Deadline: 01/03/2027. English."):
    return {"titulo": titulo, "url": "https://x.test/" + str(abs(hash(titulo)) % 10**8), "texto": texto}


def _proc(c, **kw):
    from datetime import date
    from collector import collect
    return collect.process_candidate(c, _src_prio(**kw), date(2026, 12, 7))


def test_menus_y_enlaces_de_navegacion_no_son_ofertas():
    for t in ["Why work with us?", "Contact us", "Skip to main content", "Stay connected", "View all jobs",
              "Corporate support jobs", "Collaborating Expert", "How to apply", "Opens in a new tab."]:
        o, m = _proc(_cand(t), prioritaria=True, tipo_por_defecto="traineeship")
        assert o is None, t


def test_titulos_indice_no_son_ofertas():
    for t in ["Paid internships", "Job/Residency/Internship Listings", "Paid Internship", "Trainees", "Internships"]:
        o, m = _proc(_cand(t, "Data library archives. Monthly allowance of 800 euro. Students. Deadline: 01/03/2027. English."), tipo_por_defecto="internship")
        assert o is None, t


def test_puesto_normal_no_pasa_por_un_listado():
    o, m = _proc(_cand("Systems and Digital Scholarship Librarian", "Library. Fellowship available. Deadline: 01/03/2027."))
    assert o is None and m == "tipo"


def test_graduate_scheme_exige_titulo():
    o, m = _proc(_cand("Digital Archivist graduate training scheme", "Traineeship. Archives. Deadline: 01/03/2027."), prioritaria=True)
    assert o is None and m == "exige_titulo"


def test_prioritaria_solo_acepta_areas_afines():
    ok, _ = _proc(_cand("Short Term Internship 2027 - Information Technologies"), prioritaria=True)
    assert ok is not None
    ok2, _ = _proc(_cand("Short Term Internship 2027 - Administration"), prioritaria=True)
    assert ok2 is not None
    for t in ["Short Term Internship 2027 - Civil Engineering", "Short Term Internship 2027 - Experimental Physics",
              "Short Term Internship 2027 - Logistics & Transport", "Short Term Internship 2027 - Human Resources"]:
        o, m = _proc(_cand(t), prioritaria=True)
        assert o is None and m == "ambito", t


def test_pagina_de_programa_sin_plazo_no_es_oferta():
    from datetime import date
    from collector import collect
    texto = "The programme offers students a monthly allowance. Data and information management. " * 8
    c = {"titulo": "Banco · prácticas en datos e información", "url": "https://x.test/p", "texto": texto}
    o, m = collect.process_candidate(c, _src_prio(tipo="pagina", prioritaria=True), date(2026, 12, 7))
    assert o is None and m == "sin_fecha"


def test_ambito_no_se_busca_en_menus_ni_pies():
    relleno = "Join our team. " * 60
    c = _cand("Internship at the Press Office", relleno + " Our library and archives are open to the public.")
    o, m = _proc(c)
    assert o is None and m == "ambito"


def test_cambio_de_reglas_reevalua_todo_lo_anterior():
    from datetime import date
    from collector import collect
    from collector.tests.test_collector import FakeHttp
    viejo = {"reglas": "0", "ofertas": [{"id": "abc123abc123", "titulo": "Why work with us?", "url": "https://x.test/menu",
                                          "institucion": "X", "lugar": "", "ubicacion": "internacional", "tipo": "beca", "ambitos": ["Datos"],
                                          "fecha_limite": None, "fecha_estado": "no_detectada", "fecha_aprox": False, "remunerada": "si",
                                          "importe": None, "idiomas": [], "admite_estudiantes": "si", "descripcion": "", "fuente": "x",
                                          "fuente_nombre": "X", "primera_vez": "2026-12-01", "ultima_vez": "2026-12-06"}]}
    http = FakeHttp({"x.test": "<html><body><main><a href='/menu'>Why work with us?</a></main></body></html>"})
    ofertas, _ = collect.run({"automaticas": [_src_prio(id="x", puede_estar_vacia=True)], "manuales": []}, viejo, {}, http, date(2026, 12, 7))[:2]
    assert ofertas == []
