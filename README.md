# Portal de prácticas

Web personal (GitHub Pages) que recopila cada día **prácticas, becas, traineeships e internships remunerados** relacionados con Gestión de la Información y Documentación Digital: archivos, bibliotecas, gestión documental, data management/governance/stewardship, metadatos, preservación digital, repositorios y ciencia abierta, patrimonio…

Cada oferta tiene tres botones: **Descartar**, **Guardar** y **Aplicado**. La oferta sale de «Nuevas» y pasa a su pestaña. Las marcas se guardan en tu navegador.

## Qué hace (y qué no)

**Reglas que aplica el recopilador a cada oferta**

| Regla | Qué se hace |
|---|---|
| Tipo | Solo prácticas, becas, traineeships, internships (no empleo, no postdoc, no «senior»). |
| Remuneración | Se descartan las **claramente no remuneradas**. Si no se puede comprobar, se muestra con la etiqueta «Sin confirmar». |
| Título | Se descartan **siempre** las que exigen el título ya terminado (también en las instituciones de primer nivel). Si no queda claro, se muestra como «Por comprobar». |
| Ámbito | Debe haber relación con la titulación: se busca en el **título y el arranque del texto** (no en menús ni pies de página). En las instituciones de primer nivel (CERN, OCDE, BCE…) también se aceptan áreas afines en el título: administración, informática, información, datos, digital. |
| Qué es una oferta | Solo cuentan los anuncios concretos cuyo **título** dice que es una práctica, beca o traineeship. No cuentan menús, portales de empleo, índices («Paid internships»), puestos normales ni programas «graduate». Una página de programa solo cuenta si muestra un **plazo futuro**. |
| Idioma | Solo español, catalán o inglés. Se descarta si exige otro idioma (salvo alternativas tipo «inglés o francés» o idiomas «valorables»). |
| Ubicación | Cataluña: todo. Resto de España: solo organismos reconocidos. Internacional: solo instituciones de primer nivel. |
| Fecha | Solo plazos no vencidos. Las convocatorias abiertas todo el año salen como «Sin fecha límite». Al pasar el plazo, la oferta desaparece de «Nuevas»; en **Guardadas** se queda marcada como *Caducada* y en **Aplicadas** se conserva siempre. |

**Límites que conviene conocer**

- No existe una fuente única con «todas» las ofertas. El recopilador combina el **BOE** (convocatorias de becas de una lista de organismos estatales reconocidos —Cortes, CSIC, INE, Ministerio de Cultura, museos nacionales…— y las que mencionan Cataluña), varios portales con API o web legible y una lista de **convocatorias manuales** (pestaña *Fuentes*) para las instituciones que no se pueden leer automáticamente.
- Hay unas **76 fuentes automáticas**, unas pocas **convocatorias manuales** y una lista de **portales** para consultar a mano (todo en la pestaña **Fuentes**). Algunas webs bloquean los servidores de GitHub (HTTP 403), prohíben a los robots en su `robots.txt` o necesitan JavaScript: esas no se pueden leer y por eso están como enlaces manuales. La pestaña **Fuentes → «Fuentes que no se han podido leer»** muestra el error de cada una y avisa si fallan 3 días seguidos.
- **Pausa automática:** una fuente que falla 7 días seguidos se pausa y se reintenta solo una vez por semana (`python collector/collect.py --solo ID` la fuerza).
- Cuando el plazo viene dado en «días hábiles» (BOE) o la fecha no trae año, se calcula y aparece con «≈» (con 3 días de gracia antes de retirarla, por festivos locales). Confírmala siempre en la convocatoria.
- Si no se detecta ninguna fecha, la oferta muestra «No indicada»; «Sin fecha límite» se reserva para convocatorias abiertas todo el año.
- `data/cache_descartadas.json` recuerda 30 días las páginas ya descartadas por reglas estables (no remunerada, exige título…) para no volver a descargarlas.
- Detectar idioma, remuneración y requisitos a partir de texto libre es una heurística. Ante la duda, la oferta se muestra con una etiqueta de aviso en vez de ocultarse.

## Puesta en marcha (una sola vez)

1. **Sube todos los archivos** de este proyecto al repositorio `zicster31/library` (rama `main`).
2. En GitHub: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. (Solo si el paso «Guardar datos» falla con *permission denied*) En GitHub: **Settings → Actions → General → Workflow permissions → Read and write permissions**.
4. Ve a **Actions → «Actualizar ofertas» → Run workflow**. Tarda unos minutos.
5. Abre `https://zicster31.github.io/library/`.

A partir de ahí se ejecuta solo cada día (~08:30 hora de Madrid, cuando el BOE ya ha publicado) y publica la web actualizada.

> El repositorio debe ser **público** para usar Pages gratis. Las ofertas del JSON son visibles para cualquiera; tus marcas (descartadas, guardadas, aplicadas) **no**: viven solo en tu navegador.

## Portales para buscar a mano

Son útiles, pero no se leen automáticamente (listan sobre todo empleo, tienen alertas por correo o exigen registro): **Impactpool**, **Erala** (instituciones UE), **MultiLateralJobs**, **EURAXESS** (investigación y datos), **EURES**, **Eurodesk Opportunity Finder**, **UFI** (Ministerio de Exteriores; vacantes y alertas semanales), **IFLA LIBJOBS** (lista de correo), **INALJ**, **Jobs.ac.uk** (Reino Unido), las listas de empleo de cada país (Alemania, Francia, Bélgica, Canadá, Australia, Países Bajos…; casi todas en otros idiomas, que el recopilador descartaría) y el apartado de empleo de la Facultat de Biblioteconomia de la UB. Palabras clave en inglés: *librarian, cataloguing, special collections, archivist, records management, digital preservation, information/knowledge management, information governance, data governance, data steward, metadata management, research data management, data curation, open science, repository manager, digital asset management*, combinadas con *internship, traineeship, student, placement*.

## Uso diario

- **Nuevas**: ofertas por revisar. **Guardadas / Aplicadas / Descartadas**: tus marcas. Pulsa otra vez el botón activo para devolver la oferta a «Nuevas». Tras cada acción aparece «Deshacer».
- **Fuentes**: qué fuentes se leyeron hoy, cuáles fallaron (y por qué), y el calendario de convocatorias manuales con su ventana habitual.
- **Copia de seguridad** (al pie): *Exportar* descarga tus marcas; *Importar* las recupera (también sirve para pasarlas a otro equipo o navegador).
- Si borras los datos del navegador, pierdes las marcas: exporta de vez en cuando.

## Si una fuente falla

1. Mira el mensaje en **Fuentes**. Los errores típicos: `HTTP 403` (la web bloquea bots), `sin resultados` (la web cambió de maquetación) o `robots.txt no permite…` (el recopilador respeta robots.txt).
2. Abre la web de la fuente y comprueba si la dirección sigue siendo válida.
3. Edita `collector/sources.json`: cambia la `url`, o añade `"activa": false` para apagarla, o muévela a `manuales` (convocatorias con su ventana de meses) o a `portales` (enlaces de búsqueda a mano, agrupados por categoría).
4. Para depurar una sola fuente en tu ordenador: `python collector/collect.py --solo bsc`.

## Añadir una fuente

En `collector/sources.json`, dentro de `automaticas`:

```json
{
  "id": "mi_fuente",
  "nombre": "Nombre visible",
  "institucion": "Institución",
  "ubicacion": "cataluna",
  "lugar": "Barcelona",
  "tipo": "html",
  "url": "https://…/listado-de-ofertas",
  "incluir_regex": "/oferta/\\d+",
  "requiere_fecha": true
}
```

Tipos disponibles: `html` (listado de enlaces + página de detalle), `pagina` (vigila una página de programa y la analiza como una sola oferta), `rss`, `wp_json` (WordPress), `smartrecruiters` (campo `empresa`), `xml` y `boe`. Opciones útiles: `puede_estar_vacia` (lista de empleo que a veces no tiene prácticas: no da falsa alarma), `solo_reconocidas`, `prioritaria`, `tipo_por_defecto`, `ambito_por_defecto`, `remunerada: true`, `abierta_todo_el_ano: true`, `requiere_fecha`, `max_detalle`.
`ubicacion` puede ser `cataluna`, `espana` o `internacional`.

## Estructura

```
index.html, assets/        la web «Radar de prácticas» (estilo neobrutalista suave; paleta en variables CSS al principio de `assets/css/style.css`; `assets/cambios.json` alimenta la pestaña Cambios)
data/ofertas.json          ofertas vigentes (lo escribe el recopilador)
data/estado_fuentes.json   estado de las fuentes + convocatorias manuales + portales
collector/                 recopilador en Python, sources.json y pruebas
.github/workflows/         ejecución diaria + despliegue en Pages
```

Probar en local: `pip install -r collector/requirements.txt && python -m pytest collector/tests`.
Para ver la web en local hace falta un servidor (no funciona abriendo el HTML directamente): `python -m http.server` y abrir `http://localhost:8000`.

## Notas de GitHub

- GitHub pausa los workflows programados de repositorios públicos sin actividad durante 60 días. El workflow guarda datos cada día, lo que normalmente cuenta como actividad; si un día lo ves pausado, reactívalo en la pestaña *Actions*.
- Si el workflow falla, GitHub te envía un correo.
