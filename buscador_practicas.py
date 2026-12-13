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
import smtplib
import ssl
import sys
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.message import EmailMessage
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"      # ajustes de búsqueda (se pueden subir a GitHub)
SECRETS_FILE = BASE / "secretos.json"   # correo y contraseña (SOLO en tu PC)
SEEN_FILE = BASE / "seen.json"          # avisos que ya te enviaron por correo
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

PRESETS = {
    "Analista Programador / Informática": [
        "programador", "desarrollador", "developer", "software", "backend",
        "frontend", "full stack", "python", "django", "informatica", "sql",
        "web", "devops", "inteligencia artificial", "automatizacion"],
    "Datos y análisis": [
        "datos", "data", "analista de datos", "bi", "power bi", "sql",
        "estadistica", "python", "machine learning"],
    "Redes y soporte TI": [
        "soporte ti", "soporte tecnico", "redes", "infraestructura",
        "sistemas", "helpdesk", "ciberseguridad", "servidores"],
    "Diseño gráfico / UX": [
        "diseno", "disenador", "grafico", "ux", "ui", "contenido", "audiovisual"],
    "Administración y finanzas": [
        "administracion", "finanzas", "contabilidad", "contable", "analista",
        "control de gestion", "recursos humanos", "rrhh"],
    "Prevención de riesgos": ["prevencion", "riesgos", "seguridad y salud", "ssoma", "hse"],
    "Personalizada": [],
}

CONFIG_DEFECTO = {
    "carrera": "Analista Programador / Informática",
    "palabras_rol": PRESETS["Analista Programador / Informática"],
    "tipo_practica": True,
    "tipo_junior": True,
    "ubicacion": "",
    "incluir_remoto": True,
    "fuentes": {"chiletrabajos": True, "firstjob": True, "getonboard": True},
    "firstjob_paginas": 4,
    "correo_destino": "",
    "enviar_auto": True,
    "auto_horas": 0,
}
TIPO_PRACTICA = ["practic", "pasant", "trainee", "internship"]
TIPO_JUNIOR = ["junior", "sin experiencia", "recien egresad"]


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


def cargar_secretos():
    sec = {"smtp_user": "", "smtp_password": ""}
    if SECRETS_FILE.exists():
        try:
            sec.update(json.loads(SECRETS_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    sec["smtp_user"] = os.environ.get("SMTP_USER") or sec["smtp_user"]
    sec["smtp_password"] = os.environ.get("SMTP_PASSWORD") or sec["smtp_password"]
    return sec


def guardar_secretos(user, clave):
    SECRETS_FILE.write_text(json.dumps({"smtp_user": user, "smtp_password": clave}),
                            encoding="utf-8")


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
def descargar(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "es-CL,es;q=0.9"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", errors="replace")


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


FUENTES = {"chiletrabajos": fuente_chiletrabajos, "firstjob": fuente_firstjob,
           "getonboard": fuente_getonboard}


def buscar(cfg):
    """Devuelve (avisos_relevantes, lista_de_errores)."""
    encontrados, errores = [], []
    for clave, funcion in FUENTES.items():
        if not cfg["fuentes"].get(clave):
            continue
        try:
            items = funcion(cfg)
            rel = [i for i in items if es_relevante(i, cfg)]
            print(f"{clave}: {len(items)} avisos leídos, {len(rel)} relevantes")
            encontrados += rel
        except Exception as e:  # una fuente caída no detiene a las demás
            errores.append(f"{clave}: {type(e).__name__}: {e}")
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
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        s.login(user, clave)
        s.send_message(msg)


def main():
    dry = "--dry-run" in sys.argv
    cfg, sec = cargar_config(), cargar_secretos()
    vistos = cargar_vistos()
    encontrados, errores = buscar(cfg)
    for e in errores:
        print("falló", e, file=sys.stderr)
    nuevos = [i for i in encontrados if i["url"] not in vistos]
    print(f"Nuevos: {len(nuevos)}")
    for n in nuevos:
        print(f" - [{n['fuente']}] {n['titulo']}\n   {n['url']}")
    if dry or not nuevos:
        return
    destino = os.environ.get("MAIL_TO") or cfg["correo_destino"] or sec["smtp_user"]
    if sec["smtp_user"] and sec["smtp_password"]:
        enviar(nuevos, sec["smtp_user"], sec["smtp_password"], destino)
        vistos.update(n["url"] for n in nuevos)
        guardar_vistos(vistos)
        print("Correo enviado.")
    else:
        print("Sin correo configurado: no se envió nada ni se guardó nada.")


if __name__ == "__main__":
    main()
