# Buscador de prácticas

Busca ofertas de práctica y trabajo junior en varios portales, muestra los resultados
en una ventana propia y te avisa por correo cuando aparece algo nuevo.

## Descargar y usar (Windows)

1. Descarga **`dist/BuscadorVentana.exe`** y haz doble clic: se abre la ventana del
   buscador (no necesita Python ni instalación).
2. Si prefieres el navegador, pulsa **Abrir en Chrome** dentro de la app, o usa
   `dist/BuscadorPracticas.exe` (abre la página en tu navegador y muestra una consola).
3. Elige tu carrera, ajusta palabras, ubicación y portales, y pulsa **Buscar ahora**.
4. Al mover el .exe de carpeta, cópiale al lado `config.json` para conservar tus ajustes.

Alternativa con Python: doble clic en `Abrir_Buscador.bat` (requiere Python 3.10+).

## Portales (13 fuentes)

Chile: Chiletrabajos (últimos avisos y categoría prácticas), Jooble, Computrabajo,
FirstJob, Get on Board y LinkedIn (búsqueda pública, viene apagado).
En inglés, trabajo remoto: Remotive, RemoteOK, We Work Remotely (programación, diseño,
soporte y DevOps), Himalayas, Jobicy y Working Nomads.
Solo se muestran los abiertos a Chile, Latinoamérica o cualquier país. El interruptor
«Incluir avisos en inglés» los activa o desactiva todos juntos.
Para leer los avisos no necesitas cuenta en ninguno. Si un portal falla o te bloquea,
el buscador lo avisa y sigue con los demás.

## Si Jooble dice "error 403"

Jooble bloquea las lecturas automáticas. La solución estable es su API oficial, gratis:
pide una clave en jooble.org/api/about, pégala en el buscador (sección «Dónde busco»)
y guarda.

## Correo

- Los avisos se envían desde la cuenta fija `buscadorpractica@gmail.com`
  (configurada en `secretos.json`, que nunca se sube al repositorio).
- En «Recibir los avisos en» escribe el correo donde quieres recibir los avisos.
- Si lo dejas vacío, llegan a la cuenta de envío.

## Automático todos los días (sin tener el PC prendido)

1. Sube la carpeta a un repositorio **privado** de GitHub (`secretos.json` no se sube).
2. Settings → Secrets and variables → Actions: crea `SMTP_USER`, `SMTP_PASSWORD` y `MAIL_TO`.
3. Pestaña Actions → "Buscar practicas" → Run workflow.
Los ajustes salen de `config.json`: guárdalos en el buscador y sube ese archivo.

## Agregar otro portal

En `buscador_practicas.py` escribe una función `fuente_xxx(cfg)` que devuelva avisos con
`fuente, titulo, url, texto, tipo_texto` y regístrala en `FUENTES`.
