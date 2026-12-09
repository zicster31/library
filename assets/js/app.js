
function start(DATA){
"use strict";
var KEY="radar-practicas-v2", TH="portal-practicas-theme", OLD="portal-practicas-v1";
var TIPO={practicas:"Prácticas",beca:"Beca",traineeship:"Traineeship",internship:"Internship",propia:"Añadida por ti"};
var UBI={cataluna:"Cataluña",espana:"España",internacional:"Internacional"};
var IDI={es:"Español",ca:"Catalán",en:"Inglés"};
var MES=["ene","feb","mar","abr","may","jun","jul","ago","sep","oct","nov","dic"];
var MESL=["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"];
var TABS=[["nuevas","Nuevas"],["guardadas","Guardadas"],["aplicadas","Aplicadas"],["descartadas","Descartadas"],["anadir","+ Añadir oferta"],["calendario","Calendario"],["fuentes","Fuentes"],["portales","Portales"],["cambios","Cambios"]];
var S={tab:"nuevas",q:"",f:{ambito:"",ubi:"",tipo:"",idioma:"",req:"",orden:"fecha"},chips:{},pq:"",pcat:"",focus:-1,marks:{},undo:null};

function $(id){return document.getElementById(id)}
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
function safe(u){try{var x=new URL(u);return x.protocol==="https:"||x.protocol==="http:"?x.href:"#"}catch(e){return "#"}}
function fold(s){return String(s||"").normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase()}

/* ---------- fecha ---------- */
var NOW=new Date(), TODAY=new Date(NOW.getFullYear(),NOW.getMonth(),NOW.getDate());
function pd(iso){var p=iso.split("-");return new Date(+p[0],+p[1]-1,+p[2])}
function days(o){if(!o.fecha_limite)return null;var d=Math.round((pd(o.fecha_limite)-TODAY)/864e5);return d}
function expired(o){var d=days(o);if(d===null)return false;return d+(o.fecha_aprox?3:0)<0}
function iso(d){return d.getFullYear()+"-"+("0"+(d.getMonth()+1)).slice(-2)+"-"+("0"+d.getDate()).slice(-2)}
function fdate(iso){var d=pd(iso);return d.getDate()+" de "+MESL[d.getMonth()]+" de "+d.getFullYear()}

/* ---------- marcas ---------- */
function load(){
  try{var r=localStorage.getItem(KEY);if(r){var j=JSON.parse(r);if(j&&typeof j==="object")S.marks=j}
    else{var old=JSON.parse(localStorage.getItem(OLD)||"null");
      if(old&&old.items)Object.keys(old.items).forEach(function(id){var it=old.items[id];if(it&&["guardada","aplicada","descartada"].indexOf(it.estado)>=0&&it.oferta)S.marks[id]={e:it.estado,t:Date.parse(it.fecha)||Date.now(),o:it.oferta}});
      if(Object.keys(S.marks).length)save()}}catch(e){}
  restore();
}
/* una oferta marcada sigue visible aunque el robot ya no la encuentre */
function restore(){
  var have={};OF.forEach(function(o){have[o.id]=1});
  Object.keys(S.marks).forEach(function(id){var m=S.marks[id];if(m&&m.o&&!have[id]){have[id]=1;OF.push(m.o)}});
}
function save(){try{localStorage.setItem(KEY,JSON.stringify(S.marks))}catch(e){}}
function mark(id,estado){
  var prev=S.marks[id]?JSON.parse(JSON.stringify(S.marks[id])):null, cur=S.marks[id];
  var own=OF.filter(function(x){return x.id===id})[0];
  if(cur&&cur.e===estado&&own&&own.propia){
    /* una oferta añadida por ti no tiene «Nuevas» a la que volver: vuelve a Guardadas */
    if(estado==="guardada"){toast("Ya está en Guardadas");return}
    S.marks[id]=Object.assign({},cur,{e:"guardada",t:Date.now()});save();render();
    toast("Vuelve a Guardadas",function(){S.marks[id]=prev;save();render()});return}
  if(cur&&cur.e===estado){delete S.marks[id];toast("Vuelve a Nuevas",function(){S.marks[id]=prev;save();render()})}
  else{S.marks[id]=Object.assign({},cur||{},{e:estado,t:Date.now(),o:OF.filter(function(x){return x.id===id})[0]||(cur&&cur.o)});toast({guardada:"Guardada",aplicada:"Marcada como aplicada",descartada:"Descartada"}[estado],function(){if(prev)S.marks[id]=prev;else delete S.marks[id];save();render()})}
  save();render();
}
var tt;function toast(msg,undo){var t=$("toast");t.hidden=false;t.innerHTML="<span>"+esc(msg)+"</span>"+(undo?'<button type="button">Deshacer</button>':"");if(undo)t.querySelector("button").onclick=function(){undo();t.hidden=true};clearTimeout(tt);tt=setTimeout(function(){t.hidden=true},6000)}

/* ---------- datos ---------- */
var OF=DATA.ofertas;
function status(o){var m=S.marks[o.id];return m?m.e:"nuevas"}
function listFor(tab){
  var est={guardadas:"guardada",aplicadas:"aplicada",descartadas:"descartada"}[tab];
  return OF.filter(function(o){
    var m=S.marks[o.id];
    if(tab==="nuevas"){if(m||expired(o)||o.propia)return false}
    else{if(!m||m.e!==est)return false}
    return true;
  });
}
function passes(o){
  var f=S.f,q=fold(S.q);
  if(q&&fold([o.titulo,o.institucion,o.lugar,(o.ambitos||[]).join(" "),o.descripcion].join(" ")).indexOf(q)<0)return false;
  if(f.ambito&&(o.ambitos||[]).indexOf(f.ambito)<0)return false;
  if(f.ubi&&o.ubicacion!==f.ubi)return false;
  if(f.tipo&&o.tipo!==f.tipo)return false;
  if(f.idioma&&(o.idiomas||[]).indexOf(f.idioma)<0)return false;
  if(f.req&&(o.admite_estudiantes||"verificar")!==f.req)return false;
  var c=S.chips,d=days(o);
  if(c.pago&&o.remunerada!=="si")return false;
  if(c.semana&&!(d!==null&&d<=7&&d>=0))return false;
  if(c.quince&&!(d!==null&&d<=14&&d>=0))return false;
  if(c.abierta&&o.fecha_estado!=="abierta")return false;
  if(c.esp&&(o.idiomas||[]).length&&(o.idiomas||[]).indexOf("es")<0&&(o.idiomas||[]).indexOf("en")<0)return false;
  return true;
}
function sortList(l){
  var k=S.f.orden;
  return l.slice().sort(function(a,b){
    if(k==="nuevo")return (b.primera_vez||"").localeCompare(a.primera_vez||"")||a.titulo.localeCompare(b.titulo);
    if(k==="inst")return a.institucion.localeCompare(b.institucion,"es")||a.titulo.localeCompare(b.titulo);
    var da=a.fecha_limite||"9999",db=b.fecha_limite||"9999";return da.localeCompare(db)||a.titulo.localeCompare(b.titulo);
  });
}

/* ---------- cabecera ---------- */
function paintTop(){
  var vivas=listFor("nuevas"),con=vivas.filter(function(o){return o.fecha_limite}).sort(function(a,b){return a.fecha_limite.localeCompare(b.fecha_limite)});
  var st=$("sticker");
  if(con.length){var d=days(con[0]);st.innerHTML="<small>Próximo cierre</small><strong>"+(d<=0?"Hoy":d===1?"Mañana":"en "+d+" días")+"</strong><span>"+esc(con[0].institucion)+" · "+esc(fdate(con[0].fecha_limite))+"</span>"}
  else st.innerHTML="<small>Ofertas vivas</small><strong>"+vivas.length+"</strong><span>sin plazos próximos</span>";
  var g=new Date(DATA.generado);$("live").textContent="Datos del "+g.getDate()+" "+MES[g.getMonth()]+" · "+vivas.length+" ofertas por revisar";
}
function paintNav(){
  $("nav").innerHTML=TABS.map(function(t){
    var n="";
    if(t[0]==="nuevas")n=listFor("nuevas").length;
    else if(["guardadas","aplicadas","descartadas"].indexOf(t[0])>=0)n=listFor(t[0]).length;
    return '<a class="tab" href="#'+t[0]+'"'+(S.tab===t[0]?' aria-current="page"':"")+'>'+t[1]+(n!==""?" <b>"+n+"</b>":"")+"</a>";
  }).join("");
}

/* ---------- tarjetas ---------- */
function card(o,i){
  var m=S.marks[o.id],d=days(o),ex=expired(o);
  var due="";
  if(d!==null){var txt=ex?"Caducada":d<=0?"Cierra hoy":d===1?"Cierra mañana":"Quedan "+d+" d";due='<span class="due '+(ex?"":d<=7?"hot":d<=14?"soon":"")+'">'+txt+"</span>"}
  else if(o.fecha_estado==="abierta")due='<span class="due">Abierta</span>';
  var pago=o.remunerada==="si"?(o.importe?esc(o.importe)+"<small>Remunerada</small>":"Remunerada"):o.remunerada==="no"?"No remunerada<small>Indicado por ti</small>":"Sin confirmar<small>Importe sin comprobar</small>";
  var req=o.admite_estudiantes==="si"?"Admite estudiantes":"Por comprobar<small>¿Exige título terminado?</small>";
  var plazo=o.fecha_limite?esc(fdate(o.fecha_limite))+(o.fecha_aprox?"<small>≈ fecha calculada</small>":""):o.fecha_estado==="abierta"?"Todo el año":"No indicada";
  var idi=(o.idiomas||[]).map(function(x){return IDI[x]||x}).join(", ")||"No indicado";
  var areas=(o.ambitos||[]).slice(0,3).map(function(a){return "<span>"+esc(a.replace(/ \(revisar.*\)/,""))+"</span>"}).join("");
  var acts='<a class="b go" href="'+safe(o.url)+'" target="_blank" rel="noopener noreferrer">Abrir oferta</a>'+
   '<button class="b" type="button" data-id="'+o.id+'" data-m="guardada" aria-pressed="'+(m&&m.e==="guardada")+'">Guardar</button>'+
   '<button class="b" type="button" data-id="'+o.id+'" data-m="aplicada" aria-pressed="'+(m&&m.e==="aplicada")+'">Aplicado</button>'+
   '<button class="b no" type="button" data-id="'+o.id+'" data-m="descartada" aria-pressed="'+(m&&m.e==="descartada")+'">Descartar</button>'+
   (o.propia?'<button class="b" type="button" data-del="'+o.id+'">Eliminar</button>':"");
  var note=m&&m.e!=="descartada"?'<label class="sr" for="n-'+o.id+'" style="font:500 .66rem var(--mono);text-transform:uppercase;letter-spacing:.1em;color:var(--muted)">Tu nota</label><textarea class="note" id="n-'+o.id+'" data-note="'+o.id+'" placeholder="Contacto, documentos que faltan, fecha de envío…">'+esc(m.n||"")+"</textarea>":"";
  return '<li class="card'+(ex?" gone":"")+(S.focus===i?" is-focus":"")+'" data-i="'+i+'"><div class="tags"><span class="tag k">'+esc(TIPO[o.tipo]||o.tipo)+'</span><span class="tag">'+esc(UBI[o.ubicacion]||o.ubicacion)+"</span>"+(o.remunerada==="si"?'<span class="tag g">Pagada</span>':o.propia&&o.remunerada==="no"?'<span class="tag w">Sin pago</span>':"")+due+"</div>"+
   '<h3 class="title"><a href="'+safe(o.url)+'" target="_blank" rel="noopener noreferrer">'+esc(o.titulo)+"</a></h3><p class=\"inst\">"+esc(o.institucion)+(o.lugar?" · "+esc(o.lugar):"")+"</p>"+
   '<dl class="facts"><div><dt>Plazo</dt><dd>'+plazo+"</dd></div><div><dt>Remuneración</dt><dd>"+pago+"</dd></div>"+(o.propia?"":"<div><dt>Idiomas</dt><dd>"+esc(idi)+"</dd></div><div><dt>Requisitos</dt><dd>"+req+"</dd></div>")+"</dl>"+
   (areas?'<div class="areas">'+areas+"</div>":"")+
   (o.descripcion?'<details class="more"><summary>Extracto</summary><p>'+esc(o.descripcion)+"</p></details>":"")+note+'<div class="acts">'+acts+"</div></li>";
}
function opt(v,l,cur){return '<option value="'+esc(v)+'"'+(cur===v?" selected":"")+">"+esc(l)+"</option>"}
function uniq(fn){var s={};OF.forEach(function(o){fn(o).forEach(function(x){if(x)s[x]=1})});return Object.keys(s).sort(function(a,b){return a.localeCompare(b,"es")})}

function viewOffers(){
  var base=listFor(S.tab),all=sortList(base.filter(passes)),f=S.f,c=S.chips;
  var titles={nuevas:["Por revisar","Ofertas que cumplen tus reglas y aún no has tocado."],guardadas:["Guardadas","Las que quieres mirar con calma."],aplicadas:["Aplicadas","Candidaturas enviadas. Apunta en la nota cómo va cada una."],descartadas:["Descartadas","Aquí no molestan. Vuelven a Nuevas si pulsas de nuevo el botón."]}[S.tab];
  var h='<h2 class="h">'+titles[0]+'</h2><p class="sub">'+titles[1]+"</p>";
  h+='<div class="filters"><div class="row"><label class="sr" for="q" style="position:absolute;left:-999px">Buscar</label><input class="search" id="q" type="search" placeholder="Buscar por título, institución o ámbito" value="'+esc(S.q)+'">'+
   '<button class="q" type="button" data-chip="pago" aria-pressed="'+!!c.pago+'">Pagadas</button><button class="q" type="button" data-chip="semana" aria-pressed="'+!!c.semana+'">Cierran en 7 días</button><button class="q" type="button" data-chip="quince" aria-pressed="'+!!c.quince+'">En 14 días</button><button class="q" type="button" data-chip="abierta" aria-pressed="'+!!c.abierta+'">Abiertas todo el año</button><button class="q" type="button" data-chip="esp" aria-pressed="'+!!c.esp+'">Sin otros idiomas</button></div>'+
   '<div class="sel">'+
   '<label>Ámbito<select data-f="ambito">'+opt("","Todos",f.ambito)+uniq(function(o){return o.ambitos||[]}).map(function(x){return opt(x,x.replace(/ \(revisar.*\)/,""),f.ambito)}).join("")+"</select></label>"+
   '<label>Ubicación<select data-f="ubi">'+opt("","Todas",f.ubi)+Object.keys(UBI).map(function(k){return opt(k,UBI[k],f.ubi)}).join("")+"</select></label>"+
   '<label>Tipo<select data-f="tipo">'+opt("","Todos",f.tipo)+Object.keys(TIPO).map(function(k){return opt(k,TIPO[k],f.tipo)}).join("")+"</select></label>"+
   '<label>Idioma<select data-f="idioma">'+opt("","Todos",f.idioma)+Object.keys(IDI).map(function(k){return opt(k,IDI[k],f.idioma)}).join("")+"</select></label>"+
   '<label>Requisitos<select data-f="req">'+opt("","Todos",f.req)+opt("si","Admite estudiantes",f.req)+opt("verificar","Por comprobar",f.req)+"</select></label>"+
   '<label>Ordenar<select data-f="orden">'+opt("fecha","Fecha límite",f.orden)+opt("nuevo","Más recientes",f.orden)+opt("inst","Institución",f.orden)+"</select></label></div></div>";
  h+='<p class="count"><span>'+all.length+" de "+base.length+" ofertas</span><button class=\"q\" type=\"button\" id=\"clear\">Quitar filtros</button></p>";
  if(!all.length)h+='<div class="empty"><strong>Nada por aquí</strong>'+(base.length?"Ningún resultado con estos filtros.":"Todavía no hay ofertas en esta pestaña.")+"</div>";
  else h+='<ul class="grid" id="grid">'+all.map(card).join("")+"</ul>";
  h+='<p class="keys"><kbd>j</kbd> <kbd>k</kbd> moverte · <kbd>g</kbd> guardar · <kbd>a</kbd> aplicado · <kbd>d</kbd> descartar · <kbd>/</kbd> buscar</p>';
  S._shown=all;return h;
}

/* ---------- añadir oferta propia ---------- */
function normUrl(v){
  v=String(v||"").trim();if(!v)return "";
  if(!/^[a-z][a-z0-9+.-]*:/i.test(v))v="https://"+v;
  try{var x=new URL(v);if(x.protocol!=="https:"&&x.protocol!=="http:")return "";if(x.hostname.indexOf(".")<0)return "";return x.href}catch(e){return ""}
}
function urlKey(u){try{var x=new URL(u);return (x.hostname.replace(/^www\./,"")+x.pathname.replace(/\/+$/,"")+x.search).toLowerCase()}catch(e){return String(u)}}
function viewAdd(){
  var h='<h2 class="h">Añadir oferta</h2><p class="sub">¿Has encontrado una vacante fuera de la web? Apúntala aquí. Al crearla pasa a Guardadas y se ve como cualquier otra oferta.</p>';
  h+='<form class="filters add" id="add-form" novalidate>'+
   '<label class="fld">Enlace de la oferta<input id="add-url" type="url" inputmode="url" autocomplete="off" placeholder="https://…" maxlength="1000"></label>'+
   '<label class="fld">Título de la oferta<input id="add-title" type="text" autocomplete="off" maxlength="200" placeholder="Ej.: Prácticas en gestión documental"></label>'+
   '<div class="two"><label class="fld">Fecha límite<input id="add-date" type="date" min="'+iso(TODAY)+'"></label>'+
   '<label class="chk"><input id="add-open" type="checkbox"> Sin fecha límite (abierta todo el año)</label></div>'+
   '<fieldset class="fld"><legend>Ubicación</legend><div class="opts"><label class="opt"><input type="radio" name="add-ubi" value="espana"> Nacional</label><label class="opt"><input type="radio" name="add-ubi" value="internacional"> Internacional</label></div></fieldset>'+
   '<fieldset class="fld"><legend>¿Es pagada?</legend><div class="opts"><label class="opt"><input type="radio" name="add-pago" value="si"> Pagada</label><label class="opt"><input type="radio" name="add-pago" value="no"> No pagada</label></div></fieldset>'+
   '<p class="msg" id="add-msg" role="alert"></p>'+
   '<div class="row"><button class="b go" type="submit">Crear y guardar</button></div></form>';
  return h;
}
function radio(n){var r=document.querySelector('input[name="'+n+'"]:checked');return r?r.value:""}
function addOffer(){
  var msg=$("add-msg"),url=normUrl($("add-url").value),title=$("add-title").value.replace(/\s+/g," ").trim(),open=$("add-open").checked,date=open?"":$("add-date").value,ubi=radio("add-ubi"),pago=radio("add-pago");
  function bad(t,id){msg.textContent=t;var e=$(id);if(e)e.focus();return}
  if(!url)return bad("Escribe un enlace válido que empiece por http o https.","add-url");
  if(!title)return bad("Escribe el título de la oferta.","add-title");
  if(date&&!/^\d{4}-\d{2}-\d{2}$/.test(date))return bad("La fecha límite no es válida.","add-date");
  if(date&&date<iso(TODAY))return bad("La fecha límite ya ha pasado.","add-date");
  if(!ubi)return bad("Indica si es nacional o internacional.","add-form");
  if(!pago)return bad("Indica si es pagada o no.","add-form");
  var k=urlKey(url),ex=OF.filter(function(o){return urlKey(o.url)===k})[0];
  if(ex){
    var cur=S.marks[ex.id];if(!cur)mark(ex.id,"guardada");
    var dest=cur?{guardada:"guardadas",aplicada:"aplicadas",descartada:"descartadas"}[cur.e]:"guardadas";
    S.q="";S.f={ambito:"",ubi:"",tipo:"",idioma:"",req:"",orden:"fecha"};S.chips={};
    location.hash="#"+dest;toast("Esa oferta ya estaba en la web: la tienes en "+dest.charAt(0).toUpperCase()+dest.slice(1));return}
  var id="m"+Date.now().toString(36)+Math.random().toString(36).slice(2,6);
  var o={id:id,titulo:title.slice(0,200),url:url,institucion:new URL(url).hostname.replace(/^www\./,""),lugar:"",ubicacion:ubi,tipo:"propia",ambitos:[],
    fecha_limite:date||null,fecha_estado:date?"fecha":open?"abierta":"no_detectada",fecha_aprox:false,remunerada:pago,importe:null,idiomas:[],admite_estudiantes:"verificar",
    descripcion:"",fuente:"manual",fuente_nombre:"Añadida por ti",primera_vez:iso(TODAY),ultima_vez:iso(TODAY),propia:true};
  OF.push(o);S.marks[id]={e:"guardada",t:Date.now(),o:o};save();
  var ok=false;try{ok=(localStorage.getItem(KEY)||"").indexOf(id)>=0}catch(e){}
  S.q="";S.f={ambito:"",ubi:"",tipo:"",idioma:"",req:"",orden:"fecha"};S.chips={};
  location.hash="#guardadas";
  toast(ok?"Oferta añadida a Guardadas":"Añadida, pero este navegador no permite guardarla: se perderá al cerrar la página",function(){delete S.marks[id];OF.splice(OF.indexOf(o),1);save();render()});
}
function cleanOwn(o,id){
  if(!o||typeof o!=="object"||o.propia!==true||o.id!==id||!okUrl(o.url)||typeof o.titulo!=="string"||!o.titulo)return null;
  var str=function(v,n){return typeof v==="string"?v.slice(0,n):""};
  var f=typeof o.fecha_limite==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(o.fecha_limite)?o.fecha_limite:null;
  return {id:id,titulo:o.titulo.slice(0,200),url:o.url,institucion:str(o.institucion,120)||"manual",lugar:"",ubicacion:o.ubicacion==="internacional"?"internacional":"espana",tipo:"propia",ambitos:[],
    fecha_limite:f,fecha_estado:f?"fecha":o.fecha_estado==="abierta"?"abierta":"no_detectada",fecha_aprox:false,remunerada:o.remunerada==="si"?"si":"no",importe:null,idiomas:[],admite_estudiantes:"verificar",
    descripcion:"",fuente:"manual",fuente_nombre:"Añadida por ti",primera_vez:str(o.primera_vez,10),ultima_vez:str(o.ultima_vez,10),propia:true};
}

/* ---------- calendario ---------- */
function viewCal(){
  var cur=listFor("nuevas").concat(listFor("guardadas")).filter(function(o){return o.fecha_limite&&!expired(o)});
  cur.sort(function(a,b){return a.fecha_limite.localeCompare(b.fecha_limite)});
  var wk={},order=[];
  cur.forEach(function(o){var d=pd(o.fecha_limite),mon=new Date(d);mon.setDate(d.getDate()-((d.getDay()+6)%7));var k=mon.getFullYear()+"-"+mon.getMonth()+"-"+mon.getDate();if(!wk[k]){wk[k]={mon:mon,l:[]};order.push(k)}wk[k].l.push(o)});
  var h='<h2 class="h">Calendario</h2><p class="sub">Plazos de las ofertas vivas, por semana, y las ventanas habituales de las convocatorias anuales.</p>';
  h+='<h3 class="cat" style="margin-top:0">Próximos cierres</h3>';
  if(!order.length)h+='<div class="empty"><strong>Sin plazos próximos</strong>Las ofertas actuales no traen fecha límite.</div>';
  order.forEach(function(k){
    var w=wk[k],end=new Date(w.mon);end.setDate(end.getDate()+6);
    h+='<section class="week"><h3>Semana del '+w.mon.getDate()+" "+MES[w.mon.getMonth()]+(w.mon.getFullYear()!==TODAY.getFullYear()?" "+w.mon.getFullYear():"")+"<small>"+w.l.length+" cierre"+(w.l.length>1?"s":"")+"</small></h3><div>"+
    w.l.map(function(o){var d=pd(o.fecha_limite);return '<div class="ev"><div class="day">'+d.getDate()+"<small>"+MES[d.getMonth()]+(d.getFullYear()!==TODAY.getFullYear()?" "+String(d.getFullYear()).slice(2):"")+'</small></div><div><a href="'+safe(o.url)+'" target="_blank" rel="noopener noreferrer">'+esc(o.titulo)+"</a><br><span>"+esc(o.institucion)+'</span></div><span class="tag">'+esc(TIPO[o.tipo]||o.tipo)+"</span></div>"}).join("")+"</div></section>";
  });
  var sin=listFor("nuevas").filter(function(o){return !o.fecha_limite}).length;
  h+='<p class="count" style="margin-top:1rem"><span>'+sin+" ofertas más no indican fecha: míralas en Nuevas.</span></p>";
  h+='<h3 class="cat">Convocatorias anuales (mes en que suelen abrir)</h3><div class="months" style="min-width:42rem"><div class="hd"></div>'+MES.map(function(m){return '<div class="hd">'+m+"</div>"}).join("");
  DATA.manuales.forEach(function(m){
    h+='<div class="nm" title="'+esc(m.nombre)+'">'+esc(m.nombre)+"</div>";
    if(m.abierta_todo_el_ano)h+='<div class="all">Abierta todo el año</div>';
    else MES.forEach(function(_,i){var on=(m.meses||[]).indexOf(i+1)>=0;h+='<div class="'+(on?"on":"")+(i===TODAY.getMonth()?" now":"")+'">'+(on?"●":"")+"</div>"});
  });
  h+="</div>";
  h+='<h3 class="cat">Fichas de las convocatorias</h3>'+DATA.manuales.map(function(m){
    return '<div class="man"><b><a href="'+safe(m.url)+'" target="_blank" rel="noopener noreferrer">'+esc(m.nombre)+'</a></b><span>'+esc(m.institucion)+(m.lugar?" · "+esc(m.lugar):"")+"</span><span>Remuneración: "+esc(m.remunerada||"sin verificar")+" · Idiomas: "+esc(m.idiomas||"varía")+"</span><span style=\"color:var(--muted)\">"+esc(m.nota||"")+"</span></div>";
  }).join("");
  return h;
}

/* ---------- fuentes ---------- */
var COL={ok:"#0f8a43",error:"#e5322d",sin_resultados:"#ffd60a",pendiente:"#9aa0ff"};
var LAB={ok:"Leída",error:"Error",sin_resultados:"Sin resultados",pendiente:"Aún no ejecutada"};
function viewSrc(){
  var F=DATA.fuentes,cnt={ok:0,error:0,sin_resultados:0,pendiente:0};F.forEach(function(f){cnt[f.e]=(cnt[f.e]||0)+1});
  var h='<h2 class="h">Fuentes</h2><p class="sub">Qué webs rastrea el robot cada día y cuáles fallan. Las que GitHub no puede leer están en Portales y Calendario.</p>';
  h+='<div class="tiles"><div class="tile"><strong>'+F.length+'</strong><span>Fuentes automáticas</span></div><div class="tile"><strong>'+cnt.ok+'</strong><span>Leídas hoy</span></div><div class="tile"><strong>'+(cnt.error+cnt.sin_resultados)+'</strong><span>Con problemas</span></div><div class="tile"><strong>'+DATA.manuales.length+'</strong><span>Convocatorias manuales</span></div><div class="tile"><strong>'+DATA.portales.length+'</strong><span>Portales a mano</span></div></div>';
  h+='<div class="health" role="img" aria-label="Estado de las fuentes">'+Object.keys(COL).map(function(k){return cnt[k]?'<i style="width:'+(cnt[k]/F.length*100)+"%;background:"+COL[k]+'" title="'+LAB[k]+": "+cnt[k]+'"></i>':""}).join("")+"</div>";
  h+='<div class="legend">'+Object.keys(COL).map(function(k){return '<span style="--c:'+COL[k]+'">'+LAB[k]+" "+cnt[k]+"</span>"}).join("")+"</div>";
  var order={error:0,sin_resultados:1,pendiente:2,ok:3};
  F.slice().sort(function(a,b){return order[a.e]-order[b.e]||a.n.localeCompare(b.n,"es")}).forEach(function(f){
    h+='<div class="src"><span class="dot" style="--c:'+COL[f.e]+'"></span><span><b>'+(f.u?'<a href="'+safe(f.u)+'" target="_blank" rel="noopener noreferrer">'+esc(f.n)+"</a>":esc(f.n))+"</b></span><em>"+LAB[f.e]+(f.e==="ok"?" · "+f.v+" válidas":"")+"</em>"+(f.err?"<small>"+esc(f.err)+"</small>":"")+"</div>";
  });
  return h;
}

/* ---------- portales ---------- */
function viewPor(){
  var P=DATA.portales,cats=[];P.forEach(function(p){if(cats.indexOf(p.categoria)<0)cats.push(p.categoria)});cats.sort(function(a,b){return a.localeCompare(b,"es")});
  var q=fold(S.pq),list=P.filter(function(p){return(!S.pcat||p.categoria===S.pcat)&&(!q||fold(p.nombre+" "+(p.pais||"")+" "+p.categoria).indexOf(q)>=0)});
  var h='<h2 class="h">Portales</h2><p class="sub">Webs de empleo y prácticas para consultar a mano: bloquean a los robots, están en otros idiomas o son listas de correo. Busca con «internship», «traineeship», «stage» o «placement».</p>';
  h+='<div class="filters"><div class="row"><input class="search" id="pq" type="search" aria-label="Buscar portal" placeholder="Buscar portal o país" value="'+esc(S.pq)+'"><select class="sel" id="pcat" aria-label="Categoría" style="height:2.6rem;border:2px solid var(--ink);background:var(--card);padding:0 .5rem"><option value="">Todas las categorías</option>'+cats.map(function(c){return opt(c,c,S.pcat)}).join("")+"</select></div></div>";
  h+='<p class="count"><span>'+list.length+" portales</span></p>";
  var by={};list.forEach(function(p){(by[p.categoria]=by[p.categoria]||[]).push(p)});
  cats.forEach(function(c){if(!by[c])return;h+='<h3 class="cat">'+esc(c)+'</h3><div class="portals">'+by[c].sort(function(a,b){return a.nombre.localeCompare(b.nombre,"es")}).map(function(p){return '<a class="pt" href="'+safe(p.url)+'" target="_blank" rel="noopener noreferrer"><b>'+esc(p.nombre)+"</b><small>"+esc(p.pais||"")+"</small>"+(p.nota?'<span class="why">'+esc(p.nota)+"</span>":"")+"</a>"}).join("")+"</div>"});
  return h;
}

/* ---------- cambios ---------- */
function viewChg(){
  var h='<h2 class="h">Cambios</h2><p class="sub">Lo que se ha hecho en el repositorio, pull request a pull request.</p>';
  DATA.cambios.forEach(function(c){h+='<div class="man"><b>PR '+esc(c.pr)+' · '+esc(c.titulo)+'</b><ul style="margin:.3rem 0 0 1.1rem;padding:0">'+c.items.map(function(i){return "<li>"+esc(i)+"</li>"}).join("")+"</ul></div>"});
  return h;
}

/* ---------- render ---------- */
function render(keep){
  paintTop();paintNav();
  var v=$("view"),ae=document.activeElement,id=ae&&ae.id,pos=ae&&ae.selectionStart;
  var h=S.tab==="anadir"?viewAdd():S.tab==="calendario"?viewCal():S.tab==="fuentes"?viewSrc():S.tab==="portales"?viewPor():S.tab==="cambios"?viewChg():viewOffers();
  v.innerHTML=h;
  if(id&&(id==="q"||id==="pq")){var e=$(id);if(e){e.focus();try{e.setSelectionRange(pos,pos)}catch(x){}}}
}
function route(){var h=(location.hash||"").slice(1);S.tab=TABS.some(function(t){return t[0]===h})?h:"nuevas";S.focus=-1;render()}

/* ---------- eventos ---------- */
document.addEventListener("click",function(e){
  var t=e.target.closest("button");if(!t)return;
  if(t.dataset.m){mark(t.dataset.id,t.dataset.m)}
  else if(t.dataset.del){
    var id=t.dataset.del,i=OF.findIndex(function(x){return x.id===id}),o=OF[i],m=S.marks[id];if(i<0)return;
    OF.splice(i,1);delete S.marks[id];save();render();
    toast("Oferta eliminada",function(){OF.push(o);if(m)S.marks[id]=m;save();render()})}
  else if(t.dataset.chip){S.chips[t.dataset.chip]=!S.chips[t.dataset.chip];render()}
  else if(t.id==="clear"){S.q="";S.f={ambito:"",ubi:"",tipo:"",idioma:"",req:"",orden:"fecha"};S.chips={};render()}
});
document.addEventListener("input",function(e){
  var t=e.target;
  if(t.id==="q"){S.q=t.value;render()}
  else if(t.id==="pq"){S.pq=t.value;render()}
  else if(t.dataset&&t.dataset.note){var m=S.marks[t.dataset.note];if(m){m.n=t.value;save()}}
});
document.addEventListener("submit",function(e){if(e.target.id==="add-form"){e.preventDefault();addOffer()}});
document.addEventListener("change",function(e){
  var t=e.target;
  if(t.id==="add-open"){var d=$("add-date");d.disabled=t.checked;if(t.checked)d.value=""}
  else if(t.dataset&&t.dataset.f){S.f[t.dataset.f]=t.value;render()}
  else if(t.id==="pcat"){S.pcat=t.value;render()}
});
document.addEventListener("keydown",function(e){
  var tag=(e.target.tagName||"").toLowerCase();
  if(e.key==="Escape"&&!$("sheet").hidden){$("sheet").hidden=true;return}
  if(tag==="input"||tag==="textarea"||tag==="select"||e.metaKey||e.ctrlKey||e.altKey)return;
  if(["nuevas","guardadas","aplicadas","descartadas"].indexOf(S.tab)<0)return;
  var n=(S._shown||[]).length;
  if(e.key==="/"){e.preventDefault();var q=$("q");if(q)q.focus();return}
  if(e.key==="j"||e.key==="k"){if(!n)return;S.focus=Math.max(0,Math.min(n-1,S.focus+(e.key==="j"?1:-1)));render();var c=document.querySelector(".card.is-focus");if(c)c.scrollIntoView({block:"center",behavior:"smooth"});return}
  var map={g:"guardada",a:"aplicada",d:"descartada"};
  if(map[e.key]&&S.focus>=0&&S._shown[S.focus]){var o=S._shown[S.focus];mark(o.id,map[e.key])}
});
window.addEventListener("hashchange",route);
$("btn-theme").onclick=function(){var r=document.documentElement,d=r.getAttribute("data-theme")==="dark"||(!r.getAttribute("data-theme")&&matchMedia("(prefers-color-scheme: dark)").matches);var n=d?"light":"dark";r.setAttribute("data-theme",n);try{localStorage.setItem(TH,n)}catch(e){}};
$("btn-marks").onclick=function(){$("marks-text").value=JSON.stringify(S.marks,null,1);$("marks-msg").textContent="";$("sheet").hidden=false;$("marks-text").focus()};
$("marks-close").onclick=function(){$("sheet").hidden=true};
$("marks-copy").onclick=function(){var t=$("marks-text");t.select();var ok=false;try{ok=navigator.clipboard&&navigator.clipboard.writeText(t.value);if(ok&&ok.then)ok.then(function(){$("marks-msg").textContent="Copiado."},function(){$("marks-msg").textContent="Selecciona el texto y cópialo con Ctrl+C."});else $("marks-msg").textContent="Selecciona el texto y cópialo con Ctrl+C."}catch(e){$("marks-msg").textContent="Selecciona el texto y cópialo con Ctrl+C."}};
$("marks-import").onclick=function(){try{var j=JSON.parse($("marks-text").value);if(!j||typeof j!=="object"||Array.isArray(j))throw 0;var n=0,ids={};OF.forEach(function(o){ids[o.id]=1});Object.keys(j).forEach(function(k){var m=j[k];if(m&&["guardada","aplicada","descartada"].indexOf(m.e)>=0&&/^[A-Za-z0-9_-]{1,64}$/.test(k)){var own=cleanOwn(m.o,k),mk={e:m.e,n:typeof m.n==="string"?m.n.slice(0,2000):"",t:+m.t||Date.now()};if(own)mk.o=own;S.marks[k]=mk;n++}});restore();save();render();$("marks-msg").textContent="Importadas "+n+" marcas."}catch(e){$("marks-msg").textContent="Ese texto no es un JSON de marcas válido."}};

try{var th=localStorage.getItem(TH);if(th)document.documentElement.setAttribute("data-theme",th)}catch(e){}
load();route();
}

function getJSON(u){return fetch(u+"?t="+Date.now(),{cache:"no-store"}).then(function(r){if(!r.ok)throw new Error("HTTP "+r.status);return r.json()})}
function okUrl(u){try{var x=new URL(u);return x.protocol==="https:"||x.protocol==="http:"}catch(e){return false}}
function validOffer(o){return o&&typeof o==="object"&&typeof o.id==="string"&&/^[A-Za-z0-9_-]{4,40}$/.test(o.id)&&typeof o.titulo==="string"&&o.titulo&&okUrl(o.url)}
function boot(){
  Promise.all([getJSON("data/ofertas.json"),getJSON("data/estado_fuentes.json").catch(function(){return {}}),getJSON("assets/cambios.json").catch(function(){return []})]).then(function(r){
    var o=r[0]||{},e=r[1]||{};
    start({
      generado:o.generado||e.generado||new Date().toISOString(),
      ofertas:(Array.isArray(o.ofertas)?o.ofertas:[]).filter(validOffer),
      fuentes:(Array.isArray(e.fuentes)?e.fuentes:[]).map(function(f){return {id:f.id,n:f.nombre,i:f.institucion,u:f.url||"",t:f.tipo,e:f.estado||"pendiente",f:f.fallos_consecutivos||0,v:f.validas||0,err:f.error||""}}),
      manuales:Array.isArray(e.manuales)?e.manuales:[],
      portales:Array.isArray(e.portales)?e.portales:[],
      cambios:Array.isArray(r[2])?r[2]:[]
    });
  }).catch(function(err){
    var v=document.getElementById("view");
    if(v){var p=document.createElement("p");p.className="sub";p.textContent="No se han podido cargar los datos ("+(err&&err.message||err)+"). Si abres el archivo directamente, usa un servidor local o la web publicada.";v.appendChild(p)}
  });
}
boot();
