# Buscador de prácticas (con ventana)

## Usar en tu PC (Windows)
1. Instala Python desde python.org (marca "Add python.exe to PATH"; ya incluye la ventana).
2. Descomprime esta carpeta y haz doble clic en `Abrir_Buscador.bat`.
3. En la ventana elige tu carrera, ajusta las palabras, ubicación y fuentes, y pulsa **Buscar ahora**.
   Doble clic en un aviso lo abre en el navegador.

### Correo
- Necesitas un Gmail con verificación en 2 pasos y una **contraseña de aplicación**
  (Cuenta de Google → Seguridad → Contraseñas de aplicaciones).
- Escríbelos en la ventana y pulsa **Enviar correo de prueba**.
- "Buscar solo cada N horas" funciona mientras la ventana esté abierta.
- Tu Gmail y contraseña se guardan en `secretos.json`, solo en tu PC. No lo subas a ningún sitio.

## Automático todos los días (sin tener el PC prendido)
1. Sube esta carpeta a un repositorio **privado** de GitHub (sin `secretos.json`; ya está en `.gitignore`).
2. Settings → Secrets and variables → Actions: crea `SMTP_USER`, `SMTP_PASSWORD` y `MAIL_TO`.
3. Pestaña Actions → "Buscar practicas" → Run workflow.
Los ajustes de búsqueda salen de `config.json`: cámbialos en la ventana, pulsa **Guardar ajustes**
y sube el nuevo `config.json` al repositorio.

## Sin ventana
    python buscador_practicas.py --dry-run
