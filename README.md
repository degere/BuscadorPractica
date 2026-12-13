# Buscador de prácticas

## Usar en tu PC (Windows)
1. Instala Python desde python.org (marca "Add python.exe to PATH").
2. Descomprime la carpeta y haz doble clic en `Abrir_Buscador.bat`.
   Se abre una ventana negra (déjala abierta) y tu navegador con el buscador.
3. Elige tu carrera, ajusta palabras, ubicación y portales, y pulsa **Buscar ahora**.

`Abrir_Ventana_Clasica.bat` abre la versión anterior, más simple.

## Portales (13 fuentes)
Chile: Chiletrabajos (últimos avisos y categoría prácticas), Jooble, Computrabajo, FirstJob, Get on Board y
LinkedIn (búsqueda pública, viene apagado).
En inglés, trabajo remoto: Remotive, RemoteOK, We Work Remotely, Himalayas, Jobicy y Working Nomads.
Solo se muestran los abiertos a Chile, Latinoamérica o cualquier país. El interruptor
«Incluir avisos en inglés» los activa o desactiva todos juntos.
Para leer los avisos no necesitas cuenta en ninguno. Si un portal falla o te bloquea, el buscador lo
avisa y sigue con los demás.

## Si Jooble dice "error 403"
Jooble a veces bloquea las lecturas automáticas. La solución estable es su API oficial, gratis:
pide una clave en jooble.org/api/about, pégala en el buscador (sección «Dónde busco») y guarda.
Para la versión de GitHub, crea además el secreto `JOOBLE_KEY`.

## Correo
- Usa un Gmail con verificación en 2 pasos y una contraseña de aplicación (myaccount.google.com/apppasswords).
- Puedes crear un Gmail solo para esto: envía los avisos a tu correo de siempre.
- Tu Gmail y contraseña se guardan en `secretos.json`, solo en tu PC. No lo compartas ni lo subas.

## Automático todos los días (sin tener el PC prendido)
1. Sube la carpeta a un repositorio **privado** de GitHub (`secretos.json` no se sube).
2. Settings → Secrets and variables → Actions: crea `SMTP_USER`, `SMTP_PASSWORD` y `MAIL_TO`.
3. Pestaña Actions → "Buscar practicas" → Run workflow.
Los ajustes salen de `config.json`: guárdalos en el buscador y sube ese archivo.

## Agregar otro portal
En `buscador_practicas.py` escribe una función `fuente_xxx(cfg)` que devuelva avisos con
`fuente, titulo, url, texto, tipo_texto` y regístrala en `FUENTES`.
