# Minutito Musical (@minutitomusical) — Reels automáticos para Instagram

Un canal para músicos: teoría y armonía, y más adelante instrumentos, estilos, lectura musical…

Todos los días, sin tocar nada:

1. **Guion:** Claude escribe el guion del siguiente tema de `temas.txt`. El sistema lo valida y, si algo está mal, se lo devuelve para que lo corrija.
2. **Vídeo:** el sistema genera un Reel vertical (teclado animado, voz femenina, acordes sonando, subtítulos). Las notas de cada acorde las calcula el código, nunca la IA, así que la teoría siempre está bien.
3. **Aviso:** te llega un **issue de GitHub** (email o app de GitHub en el móvil) con el vídeo, el texto del post y el guion.
4. **Aprobación:** comentas `/publicar` y se sube a Instagram con la etiqueta "Hecho con IA". O comentas `/descartar`.

Si algún día quieres que publique sin pedir permiso, activa la variable `AUTO_PUBLISH` (ver más abajo).

**Coste aproximado:** GitHub, 0 € (repositorio público). Claude API, unos céntimos por guion. Instagram API, 0 €. La voz se genera en el propio servidor, 0 €.

---

## Puesta en marcha (una sola vez, ~30 minutos)

### 1. Instagram: cuenta profesional
- En la app de Instagram: **Configuración → Tipo de cuenta y herramientas → Cambiar a cuenta profesional** → elige **Creador**.

### 2. App de Meta (para poder publicar por API)
1. Entra en https://developers.facebook.com/apps y pulsa **Crear app**.
2. Caso de uso: **"Gestionar mensajes y contenido en Instagram"** (Instagram API). Tipo: **Empresa**. Ponle un nombre cualquiera (p. ej. "Reels teoría").
3. Dentro de la app: **Instagram → Configuración de la API con el inicio de sesión de Instagram**.
4. En **"Generar tokens de acceso"**, pulsa **Añadir cuenta**, entra con tu cuenta de Instagram y acepta los permisos.
5. Pulsa **Generar token** al lado de tu cuenta y **copia el token**. Es el `IG_ACCESS_TOKEN` y dura 60 días; el sistema lo renueva solo.
6. Copia también el **ID** que aparece junto a tu cuenta. Es el `IG_USER_ID`.

> No hace falta pasar la revisión de Meta: la app en "modo desarrollo" puede publicar en las cuentas que tú añades.

### 3. Clave de la API de Claude
- En https://console.anthropic.com → **API Keys → Create Key**. Cópiala: es el `ANTHROPIC_API_KEY`.
- Añade algo de saldo (5 € dan para meses).

### 4. Subir este proyecto a GitHub
1. Crea un repositorio vacío en https://github.com/new llamado `canal-musica`. Sin README ni nada.
2. En la terminal, dentro de la carpeta descomprimida del proyecto:
   ```bash
   cd ~/Desktop/"Canal Musica"/canal-musica
   ```
   Comprueba que estás dentro: `ls` debe mostrar `README.md`, `reels`, `temas.txt`…
   ```bash
   git init -b main
   git add -A
   git commit -m "Canal de música"
   git remote add origin https://github.com/TU_USUARIO/canal-musica.git
   git push -u origin main
   ```
   El último comando puede pedirte que inicies sesión en GitHub. Al terminar debe decir `main -> main`. Recarga la página del repositorio y verás los archivos.

### 5. Configurar el repositorio (en la web de GitHub)
1. **Settings → Pages → Build and deployment → Source: "GitHub Actions"**.
2. **Settings → Actions → General → Workflow permissions: "Read and write permissions"** → Save.
3. **Settings → Secrets and variables → Actions → New repository secret**, uno por uno:
   - `ANTHROPIC_API_KEY`: la clave del paso 3
   - `IG_ACCESS_TOKEN`: el token del paso 2
   - `IG_USER_ID`: el ID del paso 2
   - `GH_PAT`: un token de GitHub para que el sistema pueda renovar el de Instagram. Créalo en https://github.com/settings/personal-access-tokens/new: solo este repositorio, permiso **Secrets: Read and write**, caducidad 1 año.

### 6. Primera prueba
1. Pestaña **Actions → "Generar Reel diario" → Run workflow**.
2. En el campo "guion" escribe `episodios/ejemplo-dim-sus.json` (así se prueba sin gastar API) → **Run workflow**.
3. Tarda unos 5 minutos. Al terminar, en **Issues** tendrás "Reel: Acordes disminuidos y suspendidos".
4. Abre el vídeo y, si te gusta, comenta `/publicar`. Unos minutos después, el issue se cierra con el enlace al Reel.

A partir de ahí se ejecuta solo cada día a las 07:43 UTC (08:43 en Madrid, 07:43 en Dublín), con el siguiente tema de `temas.txt`.

---

## Uso diario

- **Aprobar:** comenta `/publicar` en el issue. **Descartar:** `/descartar`. Solo funcionan si los escribes tú (el dueño del repositorio).
- **Cambiar o reordenar los temas:** edita `temas.txt` (se puede hacer desde la web de GitHub). Formato: `Título | indicaciones`.
- **Ver qué se ha publicado:** `estado.json`.
- **Publicar sin aprobación:** Settings → Secrets and variables → Actions → **Variables** → `AUTO_PUBLISH` = `true`.
- **Acento y forma de hablar:** por defecto los guiones se escriben en rioplatense, con voseo ("vos tenés", "fijate"), y la voz sintética usa yeísmo rioplatense. Para español neutro, crea las variables `DIALECTO` = `neutro` y `ACENTO` = `neutro`. La voz principal (daniela) ya es argentina.
- **Otras variables opcionales:** `REEL_LABEL` (texto pequeño de arriba del vídeo, por defecto "Música"; cada guion pone la suya, p. ej. "Armonía"), `VOICE` (`ef_dora` es femenina; `em_alex` masculina), `VIDEO_BASE_URL` (si usas otro dominio).
- **Cambiar la hora:** edita la línea `cron` en `.github/workflows/generar.yml` (está en hora UTC).

## El diseño

Estilo **pizarra del profe**: tiza sobre pizarra verde, y todo se escribe y se dibuja en el momento.
- **Base de cada acorde:** pentagrama + teclado.
- **Mástil de guitarra o de bajo:** solo cuando el contenido es la aplicación a ese instrumento, no teoría pura. Para que salga, escribe en las indicaciones del tema en `temas.txt` algo como `para guitarristas` o `para bajistas`.
- **Colores:** amarillo, notas del acorde; rojo, notas a evitar; verde, lo que suena bien; celeste, la nota que cambia.
- **Volver al diseño anterior:** variable `REEL_STYLE` = `minimal`.

## La voz

Es una voz femenina rioplatense generada en local, sin pagar nada:

- **Base:** la voz «daniela» de Piper (español argentino, dataset OpenSLR 61, licencia **CC BY-SA 4.0**). Está en `assets/voz/base_daniela.wav`.
- **Motor:** Chatterbox Multilingual (licencia MIT) la clona y la vuelve más natural. Ajustes elegidos: expresividad 0.5, ritmo 0.5 (la opción B de las pruebas).
- **Crédito:** la licencia CC BY-SA pide atribución, así que cada post incluye una línea de crédito de la voz (se cambia con la variable `CREDITO_VOZ`).
- **Probar ajustes:** Actions → **"Probar voz"** → Run workflow → descarga `prueba-voz` en *Artifacts*.
- **Voz de respaldo** (más rápida, más robótica): variable `VOICE_ENGINE` = `kokoro`.

Cada vídeo tarda unos minutos más en generarse porque el servidor de GitHub no tiene tarjeta gráfica.

## Probar en tu ordenador (opcional)

```bash
pip install -r requirements.txt chatterbox-tts "setuptools<81"
python -m reels previsualizar episodios/ejemplo-dim-sus.json     # fotogramas de muestra en build/preview/
python -m reels video episodios/ejemplo-dim-sus.json salida.mp4    # vídeo completo
```
La primera vez descarga el modelo de voz (~3 GB).

## Cómo está hecho

| Archivo | Qué hace |
|---|---|
| `reels/theory.py` | Calcula las notas de cualquier cifrado y las deletrea bien (♯/♭) |
| `reels/generate.py` | Pide el guion a Claude y lo valida (cifrados, longitud, pronunciación) |
| `reels/schema.md` | Formato del guion (también se le pasa a Claude) |
| `reels/render.py` | Dibuja y monta el vídeo (1080×1920, 30 fps) |
| `reels/voice.py` | Voz local (Chatterbox + base daniela; Kokoro de respaldo); las notas entre corchetes `[Mi]` se fuerzan a pronunciarse bien |
| `reels/instagram.py` | Publica el Reel por la API de Instagram |
| `.github/workflows/` | Generación diaria, publicación al aprobar, renovación del token |

**Avisos:**
- El repositorio es público porque GitHub Pages gratis lo exige, y Pages es lo que deja el vídeo en una URL pública para que Instagram lo descargue. Nada secreto vive en el código: las claves están en *Secrets*.
- Los vídeos se guardan en la rama `media` (solo los últimos 15).
