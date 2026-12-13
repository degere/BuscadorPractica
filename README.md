# Buscador automático de prácticas (Analista Programador, Chile)

Cada día revisa Chiletrabajos, FirstJob y Get on Board, filtra avisos de práctica/junior
de programación y te envía por correo solo los que no te había mandado antes.

## Puesta en marcha
1. Crea un repositorio **privado** en GitHub y sube estos archivos (respeta la carpeta `.github/workflows/`).
2. En tu cuenta Google activa la verificación en 2 pasos y crea una **contraseña de aplicación**
   (Cuenta de Google → Seguridad → Contraseñas de aplicaciones).
3. En el repo: Settings → Secrets and variables → Actions → New repository secret:
   - `SMTP_USER`: tu correo de Gmail
   - `SMTP_PASSWORD`: la contraseña de aplicación (16 letras)
   - `MAIL_TO`: correo donde quieres recibir los avisos (puede ser el mismo)
4. Pestaña **Actions** → "Buscar practicas" → **Run workflow** para probarlo ya.

## Probar en tu PC
    python buscador_practicas.py --dry-run

## Ajustes
Edita `TIPO` y `ROL` al inicio de `buscador_practicas.py` para afinar qué avisos te llegan.
Si una fuente falla, el script lo informa en el log y sigue con las demás.
