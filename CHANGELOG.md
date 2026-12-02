# Cambios

## v1.2.1 — 2026-12-02

Corrección del análisis automático. No cambia la generación de escenarios ni el
registro de corridas: el experimento se hizo con la v1.2.0 y su registro se
analiza tal cual.

- Validez de los casos manuales (M): Xray guarda el título de una prueba
  Cucumber en un campo aparte y la definición solo con los pasos. En la v1.2.0
  110 de los 115 casos manuales se validaban sin cabecera `Scenario:` y el
  parser los rechazaba por eso. Ahora `armar_caso_manual()` reconstruye
  `Scenario: <título original>` (o `Escenario:` si los pasos están en español)
  cuando falta. No se modifica ningún paso ni el CSV original.
- El solapamiento léxico sigue usando los pasos tal como están en Xray, igual
  que en la v1.2.0, para no cambiar esa medida.
- `cifras_automaticas.json` informa `por_configuracion.M.cabeceras_reconstruidas`.
- 2 pruebas nuevas en `tests/test_evaluacion_automatica.py`.
- Se eliminan tres archivos vacíos agregados por error (`cd`, `git`, `notepad`).
