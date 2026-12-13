#!/usr/bin/env python3
"""Busca prácticas para Analista Programador en Chile y envía las nuevas por correo.

Fuentes: RSS de Chiletrabajos, listado de FirstJob y API de Get on Board.
Usa solo la biblioteca estándar de Python (sin instalar nada).

Uso:
    python buscador_practicas.py --dry-run   # muestra resultados, no envía ni guarda
    python buscador_practicas.py             # envía correo con lo nuevo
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

SEEN_FILE = Path(__file__).with_name("seen.json")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# --- Configuración: edita estas listas a gusto (sin tildes, en minúscula) ---
TIPO = [  # debe aparecer en el título (o en la etiqueta del aviso)
    r"practic", r"pasant", r"trainee", r"internship", r"sin experiencia",
    r"recien egresad", r"junior",
]
ROL = [  # debe aparecer en el título o la descripción
    r"programador", r"desarrollador", r"developer", r"software",
    r"back ?end", r"front ?end", r"full ?stack", r"python", r"django",
    r"informatic", r"\bsql\b", r"\bweb\b", r"\bdatos\b", r"\bdata\b",
    r"inteligencia artificial", r"\bia\b", r"automatiz", r"devops",
    r"soporte (ti|tecnico)", r"tecnologia", r"sistemas de informacion",
]
FIRSTJOB_PAGES = 4
GETONBOARD_QUERIES = ["practica", "practicante", "trainee", "junior python",
                      "junior backend"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def coincide(patrones, texto: str) -> bool:
    t = norm(texto)
    return any(re.search(p, t) for p in patrones)


def es_relevante(item: dict) -> bool:
    return (coincide(TIPO, item["tipo_texto"])
            and coincide(ROL, item["titulo"] + " " + item["texto"]))


def descargar(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "es-CL,es;q=0.9"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------- fuentes
def fuente_chiletrabajos():
    xml = descargar("https://www.chiletrabajos.cl/rss.xml")
    root = ET.fromstring(xml)
    out = []
    for it in root.iter("item"):
        titulo = (it.findtext("title") or "").strip()
        out.append({
            "fuente": "Chiletrabajos",
            "titulo": titulo,
            "url": (it.findtext("link") or "").strip(),
            "texto": unescape(it.findtext("description") or ""),
            "tipo_texto": titulo,
        })
    return out


class _Enlaces(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items, self._href, self._txt = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._txt = []

    def handle_data(self, data):
        if self._href:
            self._txt.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            texto = " ".join(" ".join(self._txt).split())
            self.items.append((self._href, texto))
            self._href = None


def fuente_firstjob():
    out, vistos = [], set()
    for p in range(1, FIRSTJOB_PAGES + 1):
        url = "https://firstjob.me/ofertas" + (f"?page={p}" if p > 1 else "")
        parser = _Enlaces()
        parser.feed(descargar(url))
        for href, texto in parser.items:
            if not re.search(r"/oferta/\d+/", href) or not texto:
                continue
            href = urllib.parse.urljoin("https://firstjob.me", href)
            if href in vistos:
                continue
            vistos.add(href)
            out.append({
                "fuente": "FirstJob",
                "titulo": texto[:110],
                "url": href,
                "texto": texto,
                "tipo_texto": texto,   # incluye la etiqueta "Práctica, pasantía..."
            })
    return out


def fuente_getonboard():
    out, vistos = [], set()
    for q in GETONBOARD_QUERIES:
        url = ("https://www.getonbrd.com/api/v0/search/jobs?per_page=50&query="
               + urllib.parse.quote(q))
        data = json.loads(descargar(url))
        for it in data.get("data", []):
            a = it.get("attributes", {})
            link = (a.get("links") or {}).get("public_url") or \
                   (it.get("links") or {}).get("public_url")
            titulo = a.get("title", "")
            if not link or link in vistos:
                continue
            paises = a.get("countries") or []
            if isinstance(paises, list) and paises and not any(
                    "chile" in norm(str(x)) or str(x).upper() == "CL"
                    for x in paises):
                continue
            vistos.add(link)
            out.append({
                "fuente": "Get on Board",
                "titulo": titulo,
                "url": link,
                "texto": re.sub(r"<[^>]+>", " ", unescape(a.get("description", "") or ""))[:1500],
                "tipo_texto": titulo,
            })
    return out


FUENTES = [fuente_chiletrabajos, fuente_firstjob, fuente_getonboard]


# ---------------------------------------------------------------- correo
def enviar(nuevos):
    user = os.environ.get("SMTP_USER", "")
    clave = os.environ.get("SMTP_PASSWORD", "")
    destino = os.environ.get("MAIL_TO") or user
    if not (user and clave):
        return False
    msg = EmailMessage()
    msg["Subject"] = f"{len(nuevos)} prácticas nuevas para Analista Programador"
    msg["From"] = user
    msg["To"] = destino
    texto = "\n\n".join(f"[{n['fuente']}] {n['titulo']}\n{n['url']}" for n in nuevos)
    filas = "".join(
        f"<li><b>{escape(n['fuente'])}</b>: "
        f"<a href=\"{escape(n['url'])}\">{escape(n['titulo'])}</a></li>"
        for n in nuevos)
    msg.set_content(texto)
    msg.add_alternative(f"<ul>{filas}</ul>", subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465,
                          context=ssl.create_default_context()) as s:
        s.login(user, clave)
        s.send_message(msg)
    return True


# ---------------------------------------------------------------- principal
def main():
    dry = "--dry-run" in sys.argv
    vistos = set(json.loads(SEEN_FILE.read_text())) if SEEN_FILE.exists() else set()

    encontrados = []
    for f in FUENTES:
        try:
            items = f()
            rel = [i for i in items if es_relevante(i)]
            print(f"{f.__name__}: {len(items)} avisos leídos, {len(rel)} relevantes")
            encontrados += rel
        except Exception as e:  # una fuente caída no detiene a las demás
            print(f"{f.__name__}: falló ({type(e).__name__}: {e})", file=sys.stderr)

    nuevos = [i for i in encontrados if i["url"] not in vistos]
    print(f"Nuevos: {len(nuevos)}")
    for n in nuevos:
        print(f" - [{n['fuente']}] {n['titulo']}\n   {n['url']}")
    if dry or not nuevos:
        return

    if enviar(nuevos):
        vistos.update(n["url"] for n in nuevos)
        SEEN_FILE.write_text(json.dumps(sorted(vistos)[-5000:], indent=1))
        print("Correo enviado.")
    else:
        print("Sin SMTP_USER/SMTP_PASSWORD: no se envió correo ni se guardó nada.")


if __name__ == "__main__":
    main()
