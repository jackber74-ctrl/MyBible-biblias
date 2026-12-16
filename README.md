# MyBible – Biblias libres

Paquetes de Biblias de **libre redistribución** para la app MyBible, generados automáticamente desde [eBible.org](https://ebible.org).

- Cada versión es un archivo SQLite con el texto, búsqueda de texto completo y sus metadatos: idioma, licencia y etiqueta de canon (protestante, católica, ortodoxa, solo NT, etc.).
- `catalogo.json` lista todas las versiones disponibles.
- Se descargan desde el release [`biblias`](../../releases/tag/biblias).

Solo se incluyen versiones que eBible marca como redistribuibles. Cada una conserva su licencia original; consulta el campo `license` y `license_url` de cada paquete.

## Cómo se generan

El workflow [`biblias.yml`](.github/workflows/biblias.yml) descarga el catálogo de eBible, elige las versiones libres de los idiomas configurados, las convierte con `tools/importer/build_from_ebible.py` y las publica. Se puede ejecutar a mano desde la pestaña Actions eligiendo otros idiomas.

## Diccionario bíblico (release `estudio`)

`diccionario.sqlite` es el diccionario bíblico en español de cada palabra hebrea, aramea y griega, por número Strong: acepciones con su definición, glosas, dominio de significado y versículos; todos los versículos donde aparece cada palabra; y notas de cómo la traduce la Versión Rey de Reyes. Lo genera [`tools/estudio/diccionario.py`](tools/estudio/diccionario.py) en el workflow [`estudio.yml`](.github/workflows/estudio.yml).

- Definiciones: *UBS Dictionary of Biblical Hebrew* (adaptado del *Semantic Dictionary of Biblical Hebrew*) y *UBS Dictionary of the Greek New Testament* (adaptado del léxico de Louw y Nida), edición en español, © Sociedades Bíblicas Unidas, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Por eso `diccionario.sqlite` se distribuye con la misma licencia CC BY-SA 4.0.
- Transliteración, frecuencia y versículos: STEPBible.org (Tyndale House), CC BY 4.0.
- Las palabras que UBS no trae (sobre todo partículas, preposiciones y pronombres) están escritas en español en `diccionario_complementos.tsv`; las notas de la Rey de Reyes, en `diccionario_rdr.tsv`.
