/* Portal de prácticas — lógica de la web (sin dependencias).
 * Lee data/ofertas.json y data/estado_fuentes.json (los genera el recopilador diario)
 * y guarda tus marcas (guardada / aplicada / descartada) en localStorage.
 * Todo texto de los datos se inserta con textContent: nunca como HTML.
 */
(function () {
  'use strict';

  var STORE_KEY = 'portal-practicas-v1';
  var THEME_KEY = 'portal-practicas-theme';
  var ID_RE = /^[A-Za-z0-9_-]{1,64}$/;

  var TABS = [
    { id: 'nuevas', label: 'Nuevas' },
    { id: 'guardadas', label: 'Guardadas' },
    { id: 'aplicadas', label: 'Aplicadas' },
    { id: 'descartadas', label: 'Descartadas' },
    { id: 'fuentes', label: 'Fuentes' }
  ];
  var ESTADO_DE_TAB = { guardadas: 'guardada', aplicadas: 'aplicada', descartadas: 'descartada' };
  var ESTADOS = ['guardada', 'aplicada', 'descartada'];

  var TIPO = { practicas: 'Prácticas', beca: 'Beca', traineeship: 'Traineeship', internship: 'Internship' };
  var UBIC = { cataluna: 'Cataluña', espana: 'España', internacional: 'Internacional' };
  var IDIOMA = { es: 'Español', ca: 'Catalán', en: 'Inglés' };
  var MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
  var MOTIVOS = {
    tipo: 'no es prácticas/beca',
    ambito: 'fuera de tu ámbito',
    idioma: 'pide otro idioma',
    exige_titulo: 'exige título terminado',
    no_remunerada: 'no remunerada',
    caducada: 'plazo vencido',
    sin_fecha: 'sin fecha límite detectable',
    no_reconocida: 'entidad no reconocida',
    en_cache: 'ya descartadas hace poco (no se reevalúan)'
  };

  var S = {
    tab: 'nuevas',
    ofertas: [],
    mapa: {},
    estado: null,
    errorOfertas: null,
    errorEstado: null,
    loading: true,
    store: { version: 1, items: {} },
    storageOk: true
  };
  var F = { q: '', ambito: '', ubicacion: '', tipo: '', institucion: '', idioma: '', fecha: '', estudiantes: '', orden: 'fecha' };

  /* ------------------------------------------------------------------ util */

  function $(id) { return document.getElementById(id); }

  function safeUrl(u) {
    try {
      var x = new URL(String(u), window.location.href);
      return (x.protocol === 'http:' || x.protocol === 'https:') ? x.href : null;
    } catch (e) { return null; }
  }

  function h(tag, attrs) {
    var el = document.createElement(tag);
    var a = attrs || {};
    Object.keys(a).forEach(function (k) {
      var v = a[k];
      if (v === null || v === undefined || v === false) return;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.slice(0, 2) === 'on' && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else if (k === 'href') { var u = safeUrl(v); if (u) el.setAttribute('href', u); }
      else el.setAttribute(k, v === true ? '' : String(v));
    });
    for (var i = 2; i < arguments.length; i++) append(el, arguments[i]);
    return el;
  }
  function append(el, kid) {
    if (kid === null || kid === undefined || kid === false) return;
    if (Array.isArray(kid)) { kid.forEach(function (k) { append(el, k); }); return; }
    el.appendChild(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); }

  function fold(s) { return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function todayISO() { var d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function utcDay(iso) {
    var p = String(iso).split('-');
    return Date.UTC(+p[0], +p[1] - 1, +p[2]);
  }
  function daysUntil(iso) { return Math.round((utcDay(iso) - utcDay(todayISO())) / 86400000); }
  function fmtDate(iso) {
    try {
      return new Date(utcDay(iso)).toLocaleDateString('es-ES', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    } catch (e) { return iso; }
  }
  function fmtDateTime(iso) {
    try {
      return new Date(iso).toLocaleString('es-ES', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    } catch (e) { return iso; }
  }
  /* Fechas calculadas (plazo en días hábiles): 3 días de gracia por festivos locales. */
  function addDaysISO(iso, n) {
    var d = new Date(utcDay(iso) + n * 86400000);
    return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate());
  }
  function isExpired(o) {
    if (!o.fecha_limite) return false;
    return addDaysISO(o.fecha_limite, o.fecha_aprox ? 3 : 0) < todayISO();
  }

  function uniqueSorted(arr) {
    var seen = {}, out = [];
    arr.forEach(function (x) { if (x && !seen[x]) { seen[x] = 1; out.push(x); } });
    return out.sort(function (a, b) { return a.localeCompare(b, 'es'); });
  }

  /* --------------------------------------------------------------- almacén */

  function emptyStore() { return { version: 1, items: {} }; }

  function sanitizeItems(items) {
    var out = {};
    if (!items || typeof items !== 'object') return out;
    Object.keys(items).forEach(function (id) {
      var it = items[id];
      if (!ID_RE.test(id) || !it || typeof it !== 'object') return;
      if (ESTADOS.indexOf(it.estado) < 0) return;
      var o = it.oferta;
      if (!o || typeof o !== 'object' || !o.titulo || !safeUrl(o.url)) return;
      out[id] = { estado: it.estado, fecha: typeof it.fecha === 'string' ? it.fecha : new Date().toISOString(), oferta: o };
    });
    return out;
  }

  function loadStore() {
    var raw = null;
    try { raw = window.localStorage.getItem(STORE_KEY); }
    catch (e) { S.storageOk = false; return S.store; }
    if (!raw) return emptyStore();
    try {
      var d = JSON.parse(raw);
      return { version: 1, items: sanitizeItems(d && d.items) };
    } catch (e) {
      try { window.localStorage.setItem(STORE_KEY + '-corrupto', raw); } catch (e2) { /* nada */ }
      return emptyStore();
    }
  }

  function saveStore() {
    try {
      window.localStorage.setItem(STORE_KEY, JSON.stringify(S.store));
      S.storageOk = true;
    } catch (e) { S.storageOk = false; }
  }

  /* ----------------------------------------------------------------- datos */

  function validOffer(o) {
    return o && typeof o === 'object' && typeof o.id === 'string' && ID_RE.test(o.id) &&
      typeof o.titulo === 'string' && o.titulo && safeUrl(o.url);
  }

  function fetchJSON(url) {
    return fetch(url + '?t=' + Date.now(), { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  function loadData() {
    var p1 = fetchJSON('data/ofertas.json').then(function (d) {
      var list = (d && Array.isArray(d.ofertas)) ? d.ofertas.filter(validOffer) : [];
      S.ofertas = list;
      S.mapa = {};
      list.forEach(function (o) { S.mapa[o.id] = o; });
      S.generado = d && d.generado;
    }).catch(function (e) { S.errorOfertas = String(e && e.message || e); });
    var p2 = fetchJSON('data/estado_fuentes.json').then(function (d) {
      S.estado = d && typeof d === 'object' ? d : null;
    }).catch(function (e) { S.errorEstado = String(e && e.message || e); });
    return Promise.all([p1, p2]);
  }

  /* ----------------------------------------------------------- listas/filtros */

  function current(o, id) { return S.mapa[id] || o; }

  function listFor(tab) {
    if (tab === 'nuevas') {
      return S.ofertas.filter(function (o) {
        return !S.store.items[o.id] && !isExpired(o);
      });
    }
    var estado = ESTADO_DE_TAB[tab];
    return Object.keys(S.store.items).filter(function (id) {
      return S.store.items[id].estado === estado;
    }).map(function (id) {
      var it = S.store.items[id];
      var o = Object.assign({}, current(it.oferta, id));
      o._marca = it.fecha;
      return o;
    });
  }

  function passes(o) {
    if (F.q) {
      var hay = fold([o.titulo, o.institucion, o.lugar, (o.ambitos || []).join(' '), o.descripcion, o.fuente_nombre].join(' '));
      var words = fold(F.q).split(/\s+/).filter(Boolean);
      for (var i = 0; i < words.length; i++) if (hay.indexOf(words[i]) < 0) return false;
    }
    if (F.ambito && (o.ambitos || []).indexOf(F.ambito) < 0) return false;
    if (F.ubicacion && o.ubicacion !== F.ubicacion) return false;
    if (F.tipo && o.tipo !== F.tipo) return false;
    if (F.institucion && o.institucion !== F.institucion) return false;
    if (F.idioma) {
      var ids = o.idiomas || [];
      if (F.idioma === 'ninguno') { if (ids.length) return false; }
      else if (ids.indexOf(F.idioma) < 0) return false;
    }
    if (F.estudiantes && (o.admite_estudiantes || 'verificar') !== F.estudiantes) return false;
    if (F.fecha) {
      if (F.fecha === 'sin') { if (o.fecha_limite) return false; }
      else {
        if (!o.fecha_limite) return false;
        var d = daysUntil(o.fecha_limite);
        if (d < 0 || d > Number(F.fecha)) return false;
      }
    }
    return true;
  }

  function sortList(list) {
    var by = F.orden;
    return list.slice().sort(function (a, b) {
      if (by === 'recientes') {
        return String(b._marca || b.primera_vez || '').localeCompare(String(a._marca || a.primera_vez || '')) ||
          a.titulo.localeCompare(b.titulo, 'es');
      }
      if (by === 'titulo') return a.titulo.localeCompare(b.titulo, 'es');
      if (by === 'institucion') return String(a.institucion).localeCompare(String(b.institucion), 'es') || a.titulo.localeCompare(b.titulo, 'es');
      function rank(o) { return o.fecha_limite ? (isExpired(o) ? 2 : 0) : 1; }
      var ra = rank(a), rb = rank(b);
      if (ra !== rb) return ra - rb;
      if (a.fecha_limite && b.fecha_limite && a.fecha_limite !== b.fecha_limite) return a.fecha_limite < b.fecha_limite ? -1 : 1;
      return a.titulo.localeCompare(b.titulo, 'es');
    });
  }

  /* --------------------------------------------------------------- acciones */

  function stripOffer(o) {
    var c = Object.assign({}, o);
    delete c._marca;
    return c;
  }

  var toastTimer = null;
  function toast(msg, undo) {
    var t = $('toast');
    clear(t);
    t.appendChild(h('span', { text: msg }));
    if (undo) {
      t.appendChild(h('button', { type: 'button', text: 'Deshacer', onclick: function () { undo(); hideToast(); } }));
    }
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 7000);
  }
  function hideToast() { $('toast').hidden = true; }

  var VERBO = { guardada: 'guardada', aplicada: 'marcada como aplicada', descartada: 'descartada' };

  function setEstado(o, estado) {
    var prev = S.store.items[o.id];
    var prevCopy = prev ? JSON.parse(JSON.stringify(prev)) : null;
    var msg;
    if (prev && prev.estado === estado) {
      delete S.store.items[o.id];
      msg = 'Oferta devuelta a «Nuevas».';
    } else {
      S.store.items[o.id] = { estado: estado, fecha: new Date().toISOString(), oferta: stripOffer(o) };
      msg = 'Oferta ' + VERBO[estado] + '.';
    }
    saveStore();
    refresh();
    toast(msg, function () {
      if (prevCopy) S.store.items[o.id] = prevCopy; else delete S.store.items[o.id];
      saveStore();
      refresh();
    });
  }

  /* ------------------------------------------------------------ tarjeta oferta */

  function badge(text, cls) { return h('span', { class: 'badge' + (cls ? ' ' + cls : ''), text: text }); }

  function metaItem(label, content) {
    return h('div', null, h('dt', { text: label }), h('dd', null, content));
  }

  function deadlineNode(o) {
    if (o.fecha_limite) {
      var d = daysUntil(o.fecha_limite);
      var sub;
      if (d < 0) sub = (o.fecha_aprox && !isExpired(o)) ? 'Fecha calculada: puede seguir abierta, confírmalo' : 'Plazo finalizado';
      else if (d === 0) sub = 'Termina hoy';
      else if (d === 1) sub = 'Queda 1 día';
      else sub = 'Quedan ' + d + ' días';
      if (o.fecha_aprox) sub += ' · fecha calculada: confírmala en la convocatoria';
      var strong = d >= 0 && d <= 7;
      return [
        h('span', { class: strong ? 'deadline-soon' : null, text: (o.fecha_aprox ? '≈ ' : '') + fmtDate(o.fecha_limite) }),
        h('small', { text: sub })
      ];
    }
    if (o.fecha_estado === 'abierta') return ['Sin fecha límite', h('small', { text: 'Convocatoria abierta' })];
    return ['No indicada', h('small', { text: 'No se ha podido detectar: compruébala en la web oficial' })];
  }

  function payNode(o) {
    if (o.remunerada === 'si') return o.importe ? [o.importe, h('small', { text: 'Remunerada' })] : 'Remunerada';
    return ['Sin confirmar', h('small', { text: 'No se ha podido comprobar el importe' })];
  }

  function studentsNode(o) {
    var v = o.admite_estudiantes;
    if (v === 'si') return 'Admite estudiantes';
    if (v === 'depende') return 'Depende de tu situación';
    return ['Por comprobar', h('small', { text: 'Verifica si admite no titulados' })];
  }

  function offerCard(o, tab) {
    var expired = isExpired(o);
    var url = safeUrl(o.url);
    var badges = h('div', { class: 'badges' });
    badges.appendChild(badge(TIPO[o.tipo] || 'Oferta', 'accent'));
    badges.appendChild(badge(UBIC[o.ubicacion] || 'Otra ubicación'));
    var reciente = o.primera_vez && (utcDay(todayISO()) - utcDay(o.primera_vez)) / 86400000 <= 2;
    if (tab === 'nuevas' && reciente) badges.appendChild(badge('Nueva', 'accent'));
    if (expired && tab !== 'aplicadas') badges.appendChild(badge('Caducada', 'danger'));

    var title = h('h3', { class: 'offer-title' },
      url ? h('a', { href: url, target: '_blank', rel: 'noopener noreferrer', text: o.titulo }) : o.titulo);

    var meta = h('dl', { class: 'offer-meta' },
      metaItem('Lugar', o.lugar || UBIC[o.ubicacion] || '—'),
      metaItem('Fecha límite', deadlineNode(o)),
      metaItem('Remuneración', payNode(o)),
      metaItem('Requisitos', studentsNode(o)),
      metaItem('Idiomas', (o.idiomas && o.idiomas.length) ? o.idiomas.map(function (l) { return IDIOMA[l] || l; }).join(', ') : 'No indicados'),
      metaItem('Ámbito', (o.ambitos && o.ambitos.length) ? o.ambitos.join(', ') : '—')
    );

    var st = S.store.items[o.id] ? S.store.items[o.id].estado : null;
    function actionBtn(estado, label, extra) {
      return h('button', {
        type: 'button', class: 'btn secondary sm' + (extra ? ' ' + extra : ''), text: label,
        'aria-pressed': st === estado ? 'true' : 'false',
        'aria-label': label + ': ' + o.titulo,
        onclick: function () { setEstado(o, estado); }
      });
    }
    var actions = h('div', { class: 'offer-actions' },
      url ? h('a', { class: 'btn sm link', href: url, target: '_blank', rel: 'noopener noreferrer', text: 'Ver oferta' }) : null,
      actionBtn('descartada', 'Descartar', 'danger-text'),
      actionBtn('guardada', 'Guardar'),
      actionBtn('aplicada', 'Aplicado')
    );

    var extraLines = [];
    if (o.descripcion) extraLines.push(h('p', { class: 'offer-desc', text: o.descripcion }));
    if (o._marca && tab !== 'nuevas') {
      extraLines.push(h('p', { class: 'source-line', text: 'Marcada el ' + fmtDate(String(o._marca).slice(0, 10)) + ' · Fuente: ' + (o.fuente_nombre || '—') }));
    } else if (o.fuente_nombre) {
      extraLines.push(h('p', { class: 'source-line', text: 'Fuente: ' + o.fuente_nombre }));
    }

    return h('li', { class: 'offer' + (expired ? ' is-expired' : '') },
      h('div', { class: 'offer-head' }, badges, title, h('p', { class: 'offer-inst', text: o.institucion || '' })),
      meta, extraLines, actions);
  }

  /* ------------------------------------------------------------- vista ofertas */

  var filterEls = {};

  function fillSelect(key, pairs, firstLabel) {
    var sel = filterEls[key];
    if (!sel) return;
    var cur = F[key];
    clear(sel);
    sel.appendChild(h('option', { value: '', text: firstLabel }));
    var found = cur === '';
    pairs.forEach(function (p) {
      if (p[0] === cur) found = true;
      sel.appendChild(h('option', { value: p[0], text: p[1] }));
    });
    if (!found) { F[key] = ''; }
    sel.value = F[key];
  }

  function field(label, control, cls) {
    var id = 'f-' + control.getAttribute('data-key');
    control.id = id;
    return h('div', { class: 'field' + (cls ? ' ' + cls : '') }, h('label', { for: id, text: label }), control);
  }
  function makeSelect(key, staticOpts) {
    var sel = h('select', { 'data-key': key });
    filterEls[key] = sel;
    if (staticOpts) {
      staticOpts.forEach(function (p) { sel.appendChild(h('option', { value: p[0], text: p[1] })); });
      sel.value = F[key];
    }
    sel.addEventListener('change', function () { F[key] = sel.value; refreshResults(); });
    return sel;
  }

  function buildFilters() {
    filterEls = {};
    var q = h('input', { type: 'search', 'data-key': 'q', placeholder: 'Título, institución, ámbito…', autocomplete: 'off', value: F.q });
    q.addEventListener('input', function () { F.q = q.value; refreshResults(); });
    filterEls.q = q;

    var reset = h('button', {
      type: 'button', class: 'btn secondary sm', text: 'Quitar filtros',
      onclick: function () {
        Object.keys(F).forEach(function (k) { F[k] = k === 'orden' ? 'fecha' : ''; });
        q.value = '';
        Object.keys(filterEls).forEach(function (k) { if (k !== 'q') filterEls[k].value = F[k]; });
        refreshResults();
      }
    });

    return h('form', { class: 'filters', role: 'search', 'aria-label': 'Filtros', onsubmit: function (e) { e.preventDefault(); } },
      field('Buscar', q, 'wide'),
      field('Ámbito', makeSelect('ambito')),
      field('Ubicación', makeSelect('ubicacion')),
      field('Tipo', makeSelect('tipo')),
      field('Institución', makeSelect('institucion')),
      field('Idioma', makeSelect('idioma')),
      field('Requisitos', makeSelect('estudiantes', [['', 'Todos'], ['si', 'Admite estudiantes'], ['verificar', 'Por comprobar']])),
      field('Fecha límite', makeSelect('fecha', [['', 'Cualquiera'], ['7', 'Próximos 7 días'], ['30', 'Próximos 30 días'], ['90', 'Próximos 90 días'], ['sin', 'Sin fecha límite']])),
      field('Ordenar por', makeSelect('orden', [['fecha', 'Fecha límite'], ['recientes', 'Más recientes'], ['institucion', 'Institución'], ['titulo', 'Título']])),
      h('div', { class: 'field actions' }, reset)
    );
  }

  function refreshOptions(list) {
    fillSelect('ambito', uniqueSorted([].concat.apply([], list.map(function (o) { return o.ambitos || []; }))).map(function (x) { return [x, x]; }), 'Todos');
    var ub = uniqueSorted(list.map(function (o) { return o.ubicacion; }));
    fillSelect('ubicacion', ub.map(function (x) { return [x, UBIC[x] || x]; }), 'Todas');
    fillSelect('tipo', uniqueSorted(list.map(function (o) { return o.tipo; })).map(function (x) { return [x, TIPO[x] || x]; }), 'Todos');
    fillSelect('institucion', uniqueSorted(list.map(function (o) { return o.institucion; })).map(function (x) { return [x, x]; }), 'Todas');
    fillSelect('idioma', [['es', 'Español'], ['ca', 'Catalán'], ['en', 'Inglés'], ['ninguno', 'Sin idioma indicado']], 'Todos');
  }

  var LEAD = {
    nuevas: 'Prácticas, becas, traineeships e internships remunerados que puedes solicitar sin tener el grado terminado. Descarta, guarda o marca como aplicado: la oferta saldrá de esta lista.',
    guardadas: 'Ofertas que has guardado para más adelante. Las que ya han pasado de fecha se quedan aquí marcadas como caducadas.',
    aplicadas: 'Ofertas a las que ya has aplicado. Se conservan siempre, aunque haya pasado el plazo.',
    descartadas: 'Ofertas que has descartado. No vuelven a aparecer en «Nuevas»; aquí puedes recuperarlas.'
  };
  var VACIO = {
    guardadas: 'Todavía no has guardado ninguna oferta.',
    aplicadas: 'Todavía no has marcado ninguna oferta como aplicada.',
    descartadas: 'No has descartado ninguna oferta.'
  };

  function renderOfferTab() {
    var view = $('view');
    clear(view);
    $('lead').textContent = LEAD[S.tab];
    if (S.loading) { view.appendChild(h('p', { class: 'meta-line', text: 'Cargando ofertas…' })); return; }
    var staleWarn = staleNotice();
    if (staleWarn) view.appendChild(staleWarn);
    if (S.errorOfertas && S.tab === 'nuevas') {
      view.appendChild(h('div', { class: 'notice error', role: 'alert' },
        h('p', { text: 'No se han podido cargar las ofertas (' + S.errorOfertas + ').' }),
        h('p', { text: 'Si abres el archivo index.html directamente desde el disco, el navegador lo bloquea: usa la dirección de GitHub Pages.' })));
    }
    if (!S.storageOk) {
      view.appendChild(h('div', { class: 'notice error', role: 'alert' },
        h('p', { text: 'Este navegador no permite guardar datos: tus marcas se perderán al cerrar la pestaña. Desactiva el modo privado o exporta tus marcas.' })));
    }
    view.appendChild(buildFilters());
    view.appendChild(h('div', { id: 'results' }));
    refreshResults();
  }

  function staleNotice() {
    if (!S.estado || !S.estado.fecha) return null;
    var d = -daysUntil(S.estado.fecha);
    if (d >= 3) {
      return h('div', { class: 'notice error', role: 'alert' },
        h('p', { text: 'Los datos llevan ' + d + ' días sin actualizarse. Revisa la pestaña «Actions» del repositorio en GitHub.' }));
    }
    return null;
  }

  function refreshResults() {
    var box = $('results');
    if (!box) return;
    var base = listFor(S.tab);
    refreshOptions(base);
    var list = sortList(base.filter(passes));
    clear(box);

    var meta = h('p', { class: 'meta-line' });
    if (S.tab === 'nuevas' && S.generado) meta.textContent = 'Última actualización: ' + fmtDateTime(S.generado) + '.';
    if (meta.textContent) box.appendChild(meta);

    if (!base.length) {
      if (S.tab === 'nuevas') {
        var vacio = h('div', { class: 'notice empty' });
        if (!S.ofertas.length && !S.errorOfertas) {
          vacio.appendChild(h('p', { text: 'Todavía no hay ofertas vigentes en la lista.' }));
          vacio.appendChild(h('p', null, 'Si es la primera vez, ejecuta la recopilación en GitHub (Actions → Actualizar ofertas → Run workflow). Mientras tanto, en ',
            h('a', { href: '#fuentes', text: 'Fuentes' }), ' tienes las convocatorias que se abren pronto.'));
        } else {
          vacio.appendChild(h('p', { text: 'No quedan ofertas nuevas: has revisado todas las de la lista. Mañana habrá una nueva recopilación.' }));
        }
        box.appendChild(vacio);
      } else {
        box.appendChild(h('div', { class: 'notice empty' }, h('p', { text: VACIO[S.tab] })));
      }
      return;
    }

    box.appendChild(h('p', { class: 'result-count', 'aria-live': 'polite',
      text: list.length === base.length ? base.length + (base.length === 1 ? ' oferta' : ' ofertas') : list.length + ' de ' + base.length + ' ofertas' }));
    if (!list.length) {
      box.appendChild(h('div', { class: 'notice empty' }, h('p', { text: 'Ninguna oferta coincide con los filtros actuales.' })));
      return;
    }
    var ul = h('ul', { class: 'offers' });
    list.forEach(function (o) { ul.appendChild(offerCard(o, S.tab)); });
    box.appendChild(ul);
  }

  /* --------------------------------------------------------------- vista fuentes */

  function monthsText(meses) {
    if (!meses || !meses.length) return '';
    var m = meses.slice().sort(function (a, b) { return a - b; });
    var groups = [], start = m[0], prev = m[0];
    for (var i = 1; i <= m.length; i++) {
      if (m[i] === prev + 1) { prev = m[i]; continue; }
      groups.push(start === prev ? MESES[start - 1] : MESES[start - 1] + ' – ' + MESES[prev - 1]);
      start = prev = m[i];
    }
    return groups.join(' y ');
  }

  function nextDistance(meses) {
    var now = new Date().getMonth() + 1, best = 99;
    meses.forEach(function (x) { best = Math.min(best, (x - now + 12) % 12); });
    return best;
  }

  function manualNode(m) {
    var now = new Date().getMonth() + 1;
    var enVentana = (m.meses || []).indexOf(now) >= 0;
    var badges = h('div', { class: 'badges' });
    badges.appendChild(badge(UBIC[m.ubicacion] || m.ubicacion));
    badges.appendChild(badge(m.admite_estudiantes === 'si' ? 'Admite estudiantes' : 'Depende de tu situación', m.admite_estudiantes === 'si' ? 'accent' : 'warn'));
    if (enVentana) badges.appendChild(badge('Ventana habitual: ahora', 'accent'));
    var ventana = m.abierta_todo_el_ano ? 'Abierta todo el año' :
      (m.meses && m.meses.length ? 'Convocatoria habitual: ' + monthsText(m.meses) + ' (orientativo)' : 'Fechas sin determinar');
    return h('li', { class: 'source' },
      badges,
      h('h3', { class: 'source-title' }, h('a', { href: m.url, target: '_blank', rel: 'noopener noreferrer', text: m.nombre })),
      h('p', { class: 'source-line', text: m.institucion + (m.lugar ? ' · ' + m.lugar : '') }),
      h('p', { class: 'source-line', text: ventana + ' · Remuneración: ' + (m.remunerada || 'sin verificar') + (m.idiomas ? ' · Idiomas: ' + m.idiomas : '') }),
      m.nota ? h('p', { class: 'source-line', text: m.nota }) : null);
  }

  function sourceNode(s) {
    var failing = s.estado === 'error' || s.estado === 'sin_resultados';
    var warn = failing && s.fallos_consecutivos >= 3;
    var badges = h('div', { class: 'badges' });
    badges.appendChild(badge(s.estado === 'ok' ? 'Leída' : s.estado === 'error' ? 'Error' : s.estado === 'sin_resultados' ? 'Sin resultados' : 'Desactivada',
      failing ? 'danger' : (s.estado === 'ok' ? 'accent' : '')));
    if (warn) badges.appendChild(badge('Falla desde hace ' + s.fallos_consecutivos + ' días: conviene revisarla', 'danger'));
    var details = null;
    var keys = s.descartadas ? Object.keys(s.descartadas) : [];
    if (keys.length) {
      details = h('details', null,
        h('summary', { text: 'Descartadas por tus reglas (' + keys.reduce(function (n, k) { return n + s.descartadas[k]; }, 0) + ')' }),
        h('p', { class: 'source-line', text: keys.map(function (k) { return s.descartadas[k] + ' ' + (MOTIVOS[k] || k); }).join(' · ') }));
    }
    return h('li', { class: 'source' + (failing ? ' is-failing' : '') },
      badges,
      h('h3', { class: 'source-title' }, safeUrl(s.url) ? h('a', { href: s.url, target: '_blank', rel: 'noopener noreferrer', text: s.nombre }) : s.nombre),
      h('p', { class: 'source-line', text: s.institucion + ' · Encontradas: ' + s.encontradas + ' · Ofertas válidas: ' + s.validas +
        (s.ultima_lectura ? ' · Última lectura: ' + fmtDateTime(s.ultima_lectura) : '') }),
      failing ? h('p', { class: 'source-line err', text: s.error || 'Sin detalle' }) : null,
      failing && s.ultimo_ok ? h('p', { class: 'source-line', text: 'Última vez que funcionó: ' + fmtDateTime(s.ultimo_ok) }) : null,
      s.nota ? h('p', { class: 'source-line', text: s.nota }) : null,
      details);
  }

  function renderSources() {
    var view = $('view');
    clear(view);
    $('lead').textContent = 'Estado de la recopilación diaria y convocatorias que conviene revisar a mano.';
    if (S.loading) { view.appendChild(h('p', { class: 'meta-line', text: 'Cargando…' })); return; }
    var st = S.estado;
    if (!st) {
      view.appendChild(h('div', { class: 'notice' },
        h('p', { text: S.errorEstado ? 'No se ha podido cargar el estado de las fuentes (' + S.errorEstado + ').' : 'Todavía no hay estado de fuentes: se genera en la primera recopilación.' })));
    }
    var stale = staleNotice();
    if (stale) view.appendChild(stale);

    var corrida = !!(st && st.fecha);
    if (st && !corrida) {
      view.appendChild(h('div', { class: 'notice' }, h('p', { text: 'Todavía no se ha ejecutado la primera recopilación automática. Mientras tanto, aquí abajo tienes las convocatorias para revisar a mano.' })));
    }
    if (st && corrida) {
      var r = st.resumen || {};
      view.appendChild(h('div', { class: 'summary-grid' },
        stat(r.ofertas, 'Ofertas vigentes'), stat(r.fuentes_ok, 'Fuentes leídas'),
        stat((r.fuentes_error || 0) + (r.fuentes_sin_resultados || 0), 'Con problemas'), stat(fmtDateShort(st.generado), 'Última recopilación')));

      var fuentes = Array.isArray(st.fuentes) ? st.fuentes : [];
      var malas = fuentes.filter(function (s) { return s.estado === 'error' || s.estado === 'sin_resultados'; });
      var buenas = fuentes.filter(function (s) { return s.estado === 'ok'; });
      var off = fuentes.filter(function (s) { return s.estado === 'desactivada'; });

      view.appendChild(h('h2', { text: 'Fuentes que no se han podido leer' }));
      if (malas.length) {
        view.appendChild(h('ul', { class: 'source-list' }, malas.map(sourceNode)));
      } else {
        view.appendChild(h('p', { class: 'notice', text: 'Todas las fuentes automáticas se han leído correctamente en la última recopilación.' }));
      }
      view.appendChild(manualSection(st));
      view.appendChild(portalesSection(st));

      if (buenas.length || off.length) {
        view.appendChild(h('h2', { text: 'Fuentes leídas correctamente' }));
        view.appendChild(h('ul', { class: 'source-list' }, buenas.concat(off).map(sourceNode)));
      }
    } else if (st) {
      view.appendChild(manualSection(st));
      view.appendChild(portalesSection(st));
    } else {
      view.appendChild(h('p', null, 'Mientras tanto, ejecuta la recopilación en GitHub (Actions → Actualizar ofertas → Run workflow).'));
    }
  }

  function portalesSection(st) {
    var lista = Array.isArray(st.portales) ? st.portales.filter(function (p) { return safeUrl(p.url); }) : [];
    if (!lista.length) return h('div');
    var grupos = {};
    var orden = [];
    lista.forEach(function (p) {
      if (!grupos[p.categoria]) { grupos[p.categoria] = []; orden.push(p.categoria); }
      grupos[p.categoria].push(p);
    });
    var cont = h('div', null,
      h('h2', { text: 'Portales de empleo y prácticas para buscar a mano (' + lista.length + ')' }),
      h('p', { text: 'Portales que no se leen automáticamente o que listan sobre todo empleo. Filtra por «internship», «traineeship», «stage», «placement» o «becario».' }));
    orden.forEach(function (cat) {
      var items = grupos[cat].slice().sort(function (a, b) { return a.nombre.localeCompare(b.nombre, 'es'); });
      cont.appendChild(h('details', { class: 'source' },
        h('summary', { text: cat + ' (' + items.length + ')' }),
        h('ul', { class: 'source-list' }, items.map(function (p) {
          return h('li', null,
            h('a', { href: p.url, target: '_blank', rel: 'noopener noreferrer', text: p.nombre }),
            p.pais ? h('span', { class: 'source-line', text: ' · ' + p.pais }) : null);
        }))));
    });
    return cont;
  }

  function manualSection(st) {
    if (!Array.isArray(st.manuales) || !st.manuales.length) return h('div');
    return h('div', null,
      h('h2', { text: 'Convocatorias a revisar manualmente' }),
      h('p', { text: 'Instituciones que no se pueden leer de forma automática (convocatorias anuales, portales cerrados). Las fechas son orientativas: confírmalas siempre en la web oficial.' }),
      manualList(st.manuales || []));
  }

  function manualList(list) {
    var sorted = list.slice().sort(function (a, b) {
      function key(m) {
        var now = new Date().getMonth() + 1;
        if ((m.meses || []).indexOf(now) >= 0) return 0;
        if (m.abierta_todo_el_ano) return 1;
        if (m.meses && m.meses.length) return 2 + nextDistance(m.meses);
        return 99;
      }
      return key(a) - key(b) || a.nombre.localeCompare(b.nombre, 'es');
    });
    return h('ul', { class: 'source-list' }, sorted.map(manualNode));
  }

  function stat(v, label) {
    return h('div', { class: 'stat' }, h('strong', { text: v === undefined || v === null ? '—' : String(v) }), h('span', { text: label }));
  }
  function fmtDateShort(iso) {
    if (!iso) return '—';
    try { return new Date(iso).toLocaleDateString('es-ES', { day: 'numeric', month: 'short' }); } catch (e) { return iso; }
  }

  /* ------------------------------------------------------------ nav / pie / tema */

  /* Pegatina de la cabecera: cierre más próximo entre las ofertas nuevas (solo presentación). */
  function paintSticker() {
    var box = $('hero-sticker');
    if (!box) return;
    var best = null;
    listFor('nuevas').forEach(function (o) {
      if (o.fecha_limite && (!best || o.fecha_limite < best.fecha_limite)) best = o;
    });
    if (!best) { box.hidden = true; return; }
    var d = daysUntil(best.fecha_limite);
    clear(box);
    box.appendChild(h('small', { text: 'Próximo cierre' }));
    box.appendChild(h('strong', { text: d <= 0 ? 'Hoy' : d === 1 ? 'Mañana' : 'En ' + d + ' días' }));
    box.appendChild(h('span', { text: best.institucion + ' · ' + fmtDate(best.fecha_limite) }));
    box.hidden = false;
  }

  function renderNav() {
    paintSticker();
    var nav = $('nav');
    clear(nav);
    TABS.forEach(function (t) {
      var count = null;
      if (t.id === 'nuevas') count = listFor('nuevas').length;
      else if (ESTADO_DE_TAB[t.id]) count = Object.keys(S.store.items).filter(function (id) { return S.store.items[id].estado === ESTADO_DE_TAB[t.id]; }).length;
      var a = h('a', { href: '#' + t.id, 'aria-current': S.tab === t.id ? 'page' : null }, t.label,
        count !== null ? [' ', h('span', { class: 'count', text: String(count) })] : null);
      nav.appendChild(a);
    });
  }

  function renderFooter() {
    var f = $('footer');
    var parts = [];
    if (S.generado) parts.push('Última recopilación: ' + fmtDateTime(S.generado));
    if (S.estado && S.estado.resumen) {
      var r = S.estado.resumen;
      parts.push('Fuentes: ' + r.fuentes_ok + ' correctas, ' + ((r.fuentes_error || 0) + (r.fuentes_sin_resultados || 0)) + ' con problemas');
    }
    parts.push('Tus marcas se guardan solo en este navegador');
    f.textContent = parts.join(' · ');
  }

  var SUN = '<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"></path>';
  var MOON = '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"></path>';
  function paintThemeIcon() {
    var dark = document.documentElement.getAttribute('data-theme') === 'dark';
    $('theme-btn').querySelector('svg').innerHTML = dark ? SUN : MOON; /* constante local, sin datos externos */
  }
  function toggleTheme() {
    var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { window.localStorage.setItem(THEME_KEY, next); } catch (e) { /* nada */ }
    paintThemeIcon();
  }

  /* ------------------------------------------------------------ exportar/importar */

  function exportMarks() {
    var data = { app: 'portal-practicas', version: 1, exportado: new Date().toISOString(), items: S.store.items };
    var blob = new Blob([JSON.stringify(data, null, 1)], { type: 'application/json' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a'); /* href blob: propio, no pasa por safeUrl */
    a.href = url;
    a.download = 'portal-practicas-marcas-' + todayISO() + '.json';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
    toast('Marcas exportadas.');
  }

  function importMarks(file) {
    var reader = new FileReader();
    reader.onerror = function () { toast('No se pudo leer el archivo.'); };
    reader.onload = function () {
      var data;
      try { data = JSON.parse(String(reader.result)); } catch (e) { toast('El archivo no es un JSON válido.'); return; }
      var items = sanitizeItems(data && data.items);
      var n = 0;
      Object.keys(items).forEach(function (id) {
        var cur = S.store.items[id];
        if (!cur || String(items[id].fecha) > String(cur.fecha)) { S.store.items[id] = items[id]; n++; }
      });
      saveStore();
      refresh();
      toast(n ? 'Importadas ' + n + (n === 1 ? ' marca.' : ' marcas.') : 'No había marcas nuevas que importar.');
    };
    reader.readAsText(file);
  }

  /* ----------------------------------------------------------------- arranque */

  function tabFromHash() {
    var id = (window.location.hash || '').replace(/^#\/?/, '');
    return TABS.some(function (t) { return t.id === id; }) ? id : 'nuevas';
  }

  function render() {
    renderNav();
    if (S.tab === 'fuentes') renderSources(); else renderOfferTab();
    renderFooter();
  }

  /* Actualiza lo que cambia tras marcar una oferta sin reconstruir los filtros. */
  function refresh() {
    renderNav();
    renderFooter();
    if (S.tab === 'fuentes') return;
    refreshResults();
  }

  function init() {
    S.store = loadStore();
    S.tab = tabFromHash();
    paintThemeIcon();
    $('theme-btn').addEventListener('click', toggleTheme);
    $('export-btn').addEventListener('click', exportMarks);
    $('import-btn').addEventListener('click', function () { $('import-file').click(); });
    $('import-file').addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      if (f) importMarks(f);
      e.target.value = '';
    });
    window.addEventListener('hashchange', function () { S.tab = tabFromHash(); hideToast(); render(); });
    window.addEventListener('storage', function (e) {
      if (e.key === STORE_KEY) { S.store = loadStore(); refresh(); }
    });
    render();
    loadData().then(function () { S.loading = false; render(); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
