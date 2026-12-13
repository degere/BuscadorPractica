#!/usr/bin/env python3
"""Núcleo del buscador de prácticas (lo usan la ventana y la automatización de GitHub).

Fuentes: RSS de Chiletrabajos, listado de FirstJob y API de Get on Board.
Solo usa la biblioteca estándar de Python.

Línea de comandos:
    python buscador_practicas.py --dry-run   # muestra resultados, no envía ni guarda
    python buscador_practicas.py             # envía por correo lo nuevo
"""
import json
import os
import re
import http.cookiejar
import smtplib
import ssl
import sys
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

BASE = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    # Empaquetado como .exe: los datos se guardan junto al ejecutable y los
    # recursos (html/css) se extraen en la carpeta temporal de PyInstaller.
    BASE = Path(sys.executable).resolve().parent
    _RECURSOS = Path(getattr(sys, "_MEIPASS", BASE))
else:
    _RECURSOS = BASE


def ruta_recurso(nombre):
    return _RECURSOS / nombre

CONFIG_FILE = BASE / "config.json"      # ajustes de búsqueda (se pueden subir a GitHub)
SECRETS_FILE = BASE / "secretos.json"   # correo y contraseña (SOLO en tu PC)
SEEN_FILE = BASE / "seen.json"          # avisos que ya te enviaron por correo
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
CABECERAS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}
_OPENER = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

PRESETS = {
    "Analista Programador / Informática": [
        "programador", "desarrollador", "developer", "software", "backend",
        "frontend", "full stack", "python", "django", "informática", "sql",
        "web", "devops", "inteligencia artificial", "automatización"],
    "Datos y análisis": [
        "datos", "data", "analista de datos", "bi", "power bi", "sql",
        "estadística", "python", "machine learning"],
    "Redes y soporte TI": [
        "soporte ti", "soporte técnico", "redes", "infraestructura",
        "sistemas", "helpdesk", "ciberseguridad", "servidores"],
    "Diseño gráfico / UX": [
        "diseño", "diseñador", "gráfico", "ux", "ui", "contenido", "audiovisual"],
    "Administración y finanzas": [
        "administración", "finanzas", "contabilidad", "contable", "analista",
        "control de gestión", "recursos humanos", "rrhh"],
    "Prevención de riesgos": ["prevención", "riesgos", "seguridad y salud", "ssoma", "hse"],
    "Personalizada": [],
}

CONFIG_DEFECTO = {
    "carrera": "Analista Programador / Informática",
    "palabras_rol": PRESETS["Analista Programador / Informática"],
    "tipo_practica": True,
    "tipo_junior": True,
    "ubicacion": "",
    "incluir_remoto": True,
    "incluir_ingles": True,
    "fuentes": {"chiletrabajos": True, "chiletrabajos_practicas": True, "jooble": True,
                "computrabajo": True, "firstjob": True, "getonboard": True,
                "remotive": True, "remoteok": True, "weworkremotely": True,
                "himalayas": True, "jobicy": True, "workingnomads": True,
                "linkedin": False},
    "firstjob_paginas": 4,
    "correo_destino": "",
    "enviar_auto": True,
    "auto_horas": 0,
}
TIPO_PRACTICA = ["practic", "pasant", "trainee", r"re:\bintern(s|ship|ships)?\b"]
TIPO_JUNIOR = ["junior", "sin experiencia", "recien egresad", r"re:\bentry.?level\b", r"re:\bgraduate\b"]


# ------------------------------------------------------------ configuración
def cargar_config():
    cfg = json.loads(json.dumps(CONFIG_DEFECTO))
    if CONFIG_FILE.exists():
        try:
            guardado = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            fuentes = guardado.pop("fuentes", {})
            cfg.update(guardado)
            cfg["fuentes"].update(fuentes)
        except (OSError, ValueError):
            pass
    return cfg


def guardar_config(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def _secretos_archivo():
    try:
        return json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def cargar_secretos():
    sec = {"smtp_user": "", "smtp_password": "", "jooble_key": ""}
    sec.update(_secretos_archivo())
    sec["smtp_user"] = os.environ.get("SMTP_USER") or sec["smtp_user"]
    sec["smtp_password"] = os.environ.get("SMTP_PASSWORD") or sec["smtp_password"]
    sec["jooble_key"] = os.environ.get("JOOBLE_KEY") or sec["jooble_key"]
    return sec


def guardar_secretos(user, clave, jooble=None):
    datos = _secretos_archivo()
    datos.update(smtp_user=user, smtp_password=clave)
    if jooble:
        datos["jooble_key"] = jooble
    SECRETS_FILE.write_text(json.dumps(datos), encoding="utf-8")


def cargar_vistos():
    try:
        return set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def guardar_vistos(vistos):
    SEEN_FILE.write_text(json.dumps(sorted(vistos)[-5000:], indent=1), encoding="utf-8")


# ----------------------------------------------------------------- filtrado
def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _patron(palabra):
    p = norm(palabra).strip()
    if p.startswith("re:"):          # "re:..." = expresión regular directa
        return p[3:]
    return rf"\b{re.escape(p)}\b" if len(p) <= 3 else re.escape(p)


def _coincide(palabras, texto):
    t = norm(texto)
    return any(re.search(_patron(p), t) for p in palabras if p.strip())


def es_relevante(item, cfg):
    tipos = (TIPO_PRACTICA if cfg["tipo_practica"] else []) + \
            (TIPO_JUNIOR if cfg["tipo_junior"] else [])
    if tipos and not _coincide(tipos, item["tipo_texto"]):
        return False
    roles = cfg["palabras_rol"]
    if roles and not _coincide(roles, item["titulo"] + " " + item["texto"]):
        return False
    ubic = norm(cfg["ubicacion"]).strip()
    if ubic:
        t = norm(item["titulo"] + " " + item["texto"])
        if ubic not in t and not (cfg["incluir_remoto"] and "remot" in t):
            return False
    return True


# ------------------------------------------------------------------ fuentes
def descargar(url, referer=None):
    cab = dict(CABECERAS)
    if referer:
        cab["Referer"] = referer
        cab["Sec-Fetch-Site"] = "same-origin"
    with _OPENER.open(urllib.request.Request(url, headers=cab), timeout=25) as r:
        return r.read().decode("utf-8", errors="replace")


def post_json(url, cuerpo):
    req = urllib.request.Request(
        url, data=json.dumps(cuerpo).encode("utf-8"),
        headers={"User-Agent": UA, "Content-Type": "application/json"})
    with _OPENER.open(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def fuente_chiletrabajos(cfg):
    root = ET.fromstring(descargar("https://www.chiletrabajos.cl/rss.xml"))
    out = []
    for it in root.iter("item"):
        titulo = (it.findtext("title") or "").strip()
        out.append({"fuente": "Chiletrabajos", "titulo": titulo,
                    "url": (it.findtext("link") or "").strip(),
                    "texto": unescape(it.findtext("description") or ""),
                    "tipo_texto": titulo})
    return out


class _Enlaces(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items, self._href, self._txt = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._txt = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href:
            self._txt.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.items.append((self._href, " ".join(" ".join(self._txt).split())))
            self._href = None


def fuente_firstjob(cfg):
    out, vistos = [], set()
    for p in range(1, int(cfg["firstjob_paginas"]) + 1):
        parser = _Enlaces()
        parser.feed(descargar("https://firstjob.me/ofertas" + (f"?page={p}" if p > 1 else "")))
        for href, texto in parser.items:
            if not re.search(r"/oferta/\d+/", href) or not texto:
                continue
            href = urllib.parse.urljoin("https://firstjob.me", href)
            if href in vistos:
                continue
            vistos.add(href)
            out.append({"fuente": "FirstJob", "titulo": texto[:110], "url": href,
                        "texto": texto, "tipo_texto": texto})
    return out


def fuente_getonboard(cfg):
    out, vistos = [], set()
    for q in ["practica", "practicante", "trainee", "junior"]:
        data = json.loads(descargar(
            "https://www.getonbrd.com/api/v0/search/jobs?per_page=50&query="
            + urllib.parse.quote(q)))
        for it in data.get("data", []):
            a = it.get("attributes", {})
            link = (a.get("links") or {}).get("public_url") or \
                   (it.get("links") or {}).get("public_url")
            if not link or link in vistos:
                continue
            paises = a.get("countries") or []
            if isinstance(paises, list) and paises and not any(
                    "chile" in norm(str(x)) or str(x).upper() == "CL" for x in paises):
                continue
            vistos.add(link)
            titulo = a.get("title", "")
            out.append({"fuente": "Get on Board", "titulo": titulo, "url": link,
                        "texto": re.sub(r"<[^>]+>", " ", unescape(a.get("description", "") or ""))[:1500],
                        "tipo_texto": titulo})
    return out


class _Jooble(HTMLParser):
    """Lee el listado de Jooble: cada aviso es un <h2><a href="/away/...">título</a></h2>
    seguido de descripción, empresa y lugar."""
    def __init__(self):
        super().__init__()
        self.items, self.cur = [], None
        self.in_h2 = self.in_a = False

    def handle_starttag(self, tag, attrs):
        if tag == "footer":
            self.cur = None
        elif tag == "h2":
            self.in_h2 = True
        elif tag == "a" and self.in_h2:
            href = dict(attrs).get("href") or ""
            if "/away/" in href:
                self.cur = {"href": href, "titulo": "", "extra": []}
                self.items.append(self.cur)
                self.in_a = True

    def handle_data(self, data):
        if not self.cur:
            return
        if self.in_a:
            self.cur["titulo"] += data
        elif not self.in_h2 and data.strip() and len(" ".join(self.cur["extra"])) < 500:
            self.cur["extra"].append(data.strip())

    def handle_endtag(self, tag):
        if tag == "a":
            self.in_a = False
        elif tag == "h2":
            self.in_h2 = False


def _jooble_api(cfg, key):
    out, vistos = [], set()
    lugar = cfg["ubicacion"].strip() or "Chile"
    if "chile" not in norm(lugar):
        lugar += ", Chile"
    for w in _palabras(cfg, 4):
        data = post_json(f"https://jooble.org/api/{key}",
                         {"keywords": ("practica " + w).strip(), "location": lugar, "page": "1"})
        for j in data.get("jobs", []):
            link = j.get("link", "")
            ident = str(j.get("id") or link)
            if not link or ident in vistos:
                continue
            vistos.add(ident)
            titulo = _sin_html(j.get("title"))
            texto = " ".join(filter(None, [_sin_html(j.get("snippet")), j.get("company", ""), j.get("location", "")]))
            out.append({"fuente": "Jooble", "titulo": titulo, "url": link, "id": "jooble:" + ident,
                        "texto": texto, "tipo_texto": titulo + " " + texto})
    return out


def fuente_jooble(cfg):
    key = cargar_secretos()["jooble_key"].strip()
    if key:   # vía oficial, no la bloquean
        return _jooble_api(cfg, key)
    out, vistos, error = [], set(), None
    lugar = urllib.parse.quote(cfg["ubicacion"].strip().replace(" ", "-")) if cfg["ubicacion"].strip() else "Chile"
    try:
        descargar("https://cl.jooble.org/")        # saludo inicial para recibir cookies
    except Exception:
        pass
    for w in [p for p in cfg["palabras_rol"] if len(p.strip()) > 2][:4] or [""]:
        slug = urllib.parse.quote(("practicas-" + w.strip()).strip("-").replace(" ", "-"))
        try:
            parser = _Jooble()
            parser.feed(descargar(f"https://cl.jooble.org/trabajo-{slug}/{lugar}",
                                  referer="https://cl.jooble.org/"))
        except urllib.error.HTTPError as e:
            error = e
            continue
        except Exception as e:
            error = e
            continue
        for it in parser.items:
            titulo = " ".join(it["titulo"].split())
            href = urllib.parse.urljoin("https://cl.jooble.org", it["href"])
            ident = href.split("?")[0]
            if not titulo or ident in vistos:
                continue
            vistos.add(ident)
            texto = " ".join(it["extra"])
            out.append({"fuente": "Jooble", "titulo": titulo, "url": href, "id": ident,
                        "texto": texto, "tipo_texto": titulo + " " + texto})
    if not out and error:
        if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403, 429):
            raise RuntimeError("Jooble bloqueó la lectura (error %d). Pide una clave gratis en "
                               "jooble.org/api/about y pégala en la sección «Dónde busco»." % error.code)
        raise error
    return out


def _palabras(cfg, n):
    return [p.strip() for p in cfg["palabras_rol"] if len(p.strip()) > 2][:n] or [""]


def _enlaces(url):
    parser = _Enlaces()
    parser.feed(descargar(url))
    return parser.items


def fuente_chiletrabajos_practicas(cfg):
    """Listado de la categoría 'Prácticas profesionales' de Chiletrabajos."""
    out, vistos = [], set()
    for href, texto in _enlaces("https://www.chiletrabajos.cl/trabajos/practicas"):
        if not re.search(r"/trabajo/(?!postular)[^/?#]*\d", href) or not texto:
            continue
        href = urllib.parse.urljoin("https://www.chiletrabajos.cl", href)
        if href in vistos:
            continue
        vistos.add(href)
        out.append({"fuente": "Chiletrabajos", "titulo": texto[:120], "url": href,
                    "texto": texto, "tipo_texto": "práctica " + texto})
    return out


def fuente_computrabajo(cfg):
    out, vistos, error = [], set(), None
    lugar = norm(cfg["ubicacion"]).strip().replace(" ", "-")
    for w in _palabras(cfg, 3):
        slug = re.sub(r"[^a-z0-9-]+", "-", norm("practica " + w).replace(" ", "-")).strip("-")
        url = f"https://cl.computrabajo.com/trabajo-de-{slug}" + (f"-en-{lugar}" if lugar else "")
        try:
            filas = _enlaces(url)
        except Exception as e:
            error = e
            continue
        for href, texto in filas:
            if "/ofertas-de-trabajo/oferta-de-trabajo" not in href or not texto:
                continue
            href = urllib.parse.urljoin("https://cl.computrabajo.com", href).split("?")[0]
            if href in vistos:
                continue
            vistos.add(href)
            out.append({"fuente": "Computrabajo", "titulo": texto[:120], "url": href,
                        "texto": texto + " " + w, "tipo_texto": texto})
    if not out and error:
        raise error
    return out


def fuente_linkedin(cfg):
    """Búsqueda pública de LinkedIn (sin iniciar sesión). Puede bloquearte si abusas."""
    out, vistos, error = [], set(), None
    lugar = cfg["ubicacion"].strip()
    lugar = f"{lugar}, Chile" if lugar else "Chile"
    for w in _palabras(cfg, 3):
        url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?"
               f"keywords={urllib.parse.quote(('practica ' + w).strip())}"
               f"&location={urllib.parse.quote(lugar)}&f_TPR=r2592000&start=0")
        try:
            filas = _enlaces(url)
        except Exception as e:
            error = e
            continue
        for href, texto in filas:
            if "/jobs/view/" not in href or not texto:
                continue
            ident = href.split("?")[0]
            if ident in vistos:
                continue
            vistos.add(ident)
            out.append({"fuente": "LinkedIn", "titulo": texto[:120], "url": href, "id": ident,
                        "texto": texto + " " + w, "tipo_texto": texto})
    if not out and error:
        raise error
    return out


_REMOTO_OK = ["worldwide", "anywhere", "latam", "latin america", "south america",
              "chile", "americas", "global"]


def _remoto_ok(ubicacion):
    u = norm(ubicacion).strip()
    return (not u) or any(k in u for k in _REMOTO_OK)


def _sin_html(s):
    return " ".join(re.sub(r"<[^>]+>", " ", unescape(s or "")).split())[:1500]


def fuente_remotive(cfg):
    if not cfg.get("incluir_ingles", True):
        return []
    data = json.loads(descargar("https://remotive.com/api/remote-jobs?limit=300"))
    return [{"fuente": "Remotive (remoto)", "titulo": j.get("title", ""), "url": j.get("url", ""),
             "texto": _sin_html(j.get("description")), "tipo_texto": j.get("title", "")}
            for j in data.get("jobs", [])
            if j.get("url") and _remoto_ok(j.get("candidate_required_location"))]


def fuente_remoteok(cfg):
    if not cfg.get("incluir_ingles", True):
        return []
    data = json.loads(descargar("https://remoteok.com/api"))
    out = []
    for j in data:
        if not isinstance(j, dict) or not j.get("url") or not j.get("position"):
            continue
        if not _remoto_ok(j.get("location")):
            continue
        out.append({"fuente": "RemoteOK (remoto)", "titulo": j["position"], "url": j["url"],
                    "texto": _sin_html(j.get("description")) + " " + " ".join(j.get("tags") or []),
                    "tipo_texto": j["position"]})
    return out


def fuente_weworkremotely(cfg):
    if not cfg.get("incluir_ingles", True):
        return []
    out, vistos, error = [], set(), None
    for cat in ("remote-programming-jobs", "remote-full-stack-programming-jobs",
                "remote-back-end-programming-jobs", "remote-design-jobs",
                "remote-customer-support-jobs", "remote-devops-sysadmin-jobs"):
        try:
            root = ET.fromstring(descargar(f"https://weworkremotely.com/categories/{cat}.rss"))
        except Exception as e:
            error = e
            continue
        for it in root.iter("item"):
            link = (it.findtext("link") or "").strip()
            if not link or link in vistos or not _remoto_ok(it.findtext("region")):
                continue
            vistos.add(link)
            titulo = (it.findtext("title") or "").strip()
            out.append({"fuente": "We Work Remotely (remoto)", "titulo": titulo, "url": link,
                        "texto": _sin_html(it.findtext("description")), "tipo_texto": titulo})
    if not out and error:
        raise error
    return out


def fuente_himalayas(cfg):
    """API pública de Himalayas (trabajo remoto). Solo avisos abiertos a Chile o a todo el mundo."""
    if not cfg.get("incluir_ingles", True):
        return []
    out, vistos, error = [], set(), None
    for w in _palabras(cfg, 2):
        for nivel in ("intern", "junior"):
            for pais in ("&country=CL", ""):
                url = ("https://himalayas.app/jobs/api/search?sort=recent&q="
                       + urllib.parse.quote(f"{nivel} {w}".strip()) + pais)
                try:
                    data = json.loads(descargar(url))
                except Exception as e:
                    error = e
                    continue
                for j in data.get("jobs", []):
                    guid = str(j.get("guid") or "")
                    link = guid if guid.startswith("http") else j.get("applicationLink", "")
                    restricciones = j.get("locationRestrictions") or []
                    if not link or link in vistos:
                        continue
                    if not pais and restricciones and not any(_remoto_ok(r) for r in restricciones):
                        continue
                    vistos.add(link)
                    titulo = j.get("title", "")
                    texto = _sin_html(j.get("description") or j.get("excerpt")) + " " + str(j.get("companyName", ""))
                    out.append({"fuente": "Himalayas (remoto)", "titulo": titulo, "url": link,
                                "texto": texto, "tipo_texto": titulo + " " + " ".join(map(str, j.get("seniority") or []))})
    if not out and error:
        raise error
    return out


def fuente_jobicy(cfg):
    if not cfg.get("incluir_ingles", True):
        return []
    out, vistos, error = [], set(), None
    consultas = ["count=100"] + [f"count=50&tag={urllib.parse.quote(w)}" for w in _palabras(cfg, 2) if w]
    for c in consultas:
        try:
            data = json.loads(descargar("https://jobicy.com/api/v2/remote-jobs?" + c))
        except Exception as e:
            error = e
            continue
        for j in data.get("jobs", []):
            link = j.get("url", "")
            geo = j.get("jobGeo")
            geo = " ".join(geo) if isinstance(geo, list) else (geo or "")
            if not link or link in vistos or not _remoto_ok(geo):
                continue
            vistos.add(link)
            nivel = j.get("jobLevel") or ""
            nivel = " ".join(nivel) if isinstance(nivel, list) else nivel
            titulo = _sin_html(j.get("jobTitle"))
            out.append({"fuente": "Jobicy (remoto)", "titulo": titulo, "url": link,
                        "texto": _sin_html(j.get("jobDescription") or j.get("jobExcerpt")),
                        "tipo_texto": titulo + " " + nivel})
    if not out and error:
        raise error
    return out


def fuente_workingnomads(cfg):
    if not cfg.get("incluir_ingles", True):
        return []
    data = json.loads(descargar("https://www.workingnomads.com/api/exposed_jobs/"))
    out = []
    for j in data if isinstance(data, list) else []:
        link = j.get("url", "")
        if not link or not _remoto_ok(j.get("location")):
            continue
        out.append({"fuente": "Working Nomads (remoto)", "titulo": j.get("title", ""), "url": link,
                    "texto": _sin_html(j.get("description")) + " " + str(j.get("tags") or ""),
                    "tipo_texto": j.get("title", "")})
    return out


FUENTES = {"chiletrabajos": fuente_chiletrabajos,
           "chiletrabajos_practicas": fuente_chiletrabajos_practicas,
           "jooble": fuente_jooble, "computrabajo": fuente_computrabajo,
           "firstjob": fuente_firstjob, "getonboard": fuente_getonboard,
           "remotive": fuente_remotive, "remoteok": fuente_remoteok,
           "weworkremotely": fuente_weworkremotely, "himalayas": fuente_himalayas,
           "jobicy": fuente_jobicy, "workingnomads": fuente_workingnomads,
           "linkedin": fuente_linkedin}


def clave(aviso):
    """Identificador estable de un aviso (para no repetirlo en el correo)."""
    return aviso.get("id") or aviso["url"]


def buscar(cfg):
    """Devuelve (avisos_relevantes, lista_de_errores). Las fuentes corren en paralelo."""
    activas = [(k, f) for k, f in FUENTES.items() if cfg["fuentes"].get(k)]

    def correr(par):
        nombre, funcion = par
        try:
            items = funcion(cfg)
            rel = [i for i in items if es_relevante(i, cfg)]
            print(f"{nombre}: {len(items)} avisos leídos, {len(rel)} relevantes")
            return rel, None
        except Exception as e:  # una fuente caída no detiene a las demás
            return [], f"{nombre} ({type(e).__name__}: {e})"

    with ThreadPoolExecutor(max_workers=6) as pool:
        resultados = list(pool.map(correr, activas))
    encontrados, errores, vistos = [], [], set()
    for rel, err in resultados:
        if err:
            errores.append(err)
        for a in rel:
            if clave(a) not in vistos:
                vistos.add(clave(a))
                encontrados.append(a)
    return encontrados, errores


# -------------------------------------------------------------------- correo
def enviar(avisos, user, clave, destino, asunto=None):
    msg = EmailMessage()
    msg["Subject"] = asunto or f"{len(avisos)} prácticas nuevas para ti"
    msg["From"], msg["To"] = user, destino or user
    msg.set_content("\n\n".join(f"[{a['fuente']}] {a['titulo']}\n{a['url']}" for a in avisos))
    filas = "".join(f"<li><b>{escape(a['fuente'])}</b>: "
                    f"<a href=\"{escape(a['url'])}\">{escape(a['titulo'])}</a></li>"
                    for a in avisos)
    msg.add_alternative(f"<ul>{filas}</ul>", subtype="html")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
            s.login(user, clave)
            s.send_message(msg)
    except UnicodeEncodeError:
        raise RuntimeError("La contraseña guardada tiene caracteres inválidos. "
                           "Vuelve a escribirla: es la clave de aplicación de 16 letras de Google, sin espacios.")
    except smtplib.SMTPAuthenticationError:
        raise RuntimeError("Gmail rechazó el usuario o la contraseña. Usa una contraseña de aplicación "
                           "de 16 letras (myaccount.google.com/apppasswords), no tu contraseña normal.")


def main():
    dry = "--dry-run" in sys.argv
    cfg, sec = cargar_config(), cargar_secretos()
    vistos = cargar_vistos()
    encontrados, errores = buscar(cfg)
    for e in errores:
        print("falló", e, file=sys.stderr)
    nuevos = [i for i in encontrados if clave(i) not in vistos]
    print(f"Nuevos: {len(nuevos)}")
    for n in nuevos:
        print(f" - [{n['fuente']}] {n['titulo']}\n   {n['url']}")
    if dry or not nuevos:
        return
    destino = os.environ.get("MAIL_TO") or cfg["correo_destino"] or sec["smtp_user"]
    if sec["smtp_user"] and sec["smtp_password"]:
        enviar(nuevos, sec["smtp_user"], sec["smtp_password"], destino)
        vistos.update(clave(n) for n in nuevos)
        guardar_vistos(vistos)
        print("Correo enviado.")
    else:
        print("Sin correo configurado: no se envió nada ni se guardó nada.")


if __name__ == "__main__":
    main()
