# MyBible – Biblias libres

Paquetes de Biblias de **libre redistribución** para la app MyBible, generados automáticamente desde [eBible.org](https://ebible.org).

- Cada versión es un archivo SQLite con el texto, búsqueda de texto completo y sus metadatos: idioma, licencia y etiqueta de canon (protestante, católica, ortodoxa, solo NT, etc.).
- `catalogo.json` lista todas las versiones disponibles.
- Se descargan desde el release [`biblias`](../../releases/tag/biblias).

Solo se incluyen versiones que eBible marca como redistribuibles. Cada una conserva su licencia original; consulta el campo `license` y `license_url` de cada paquete.

## Cómo se generan

El workflow [`biblias.yml`](.github/workflows/biblias.yml) descarga el catálogo de eBible, elige las versiones libres de los idiomas configurados, las convierte con `tools/importer/build_from_ebible.py` y las publica. Se puede ejecutar a mano desde la pestaña Actions eligiendo otros idiomas.
