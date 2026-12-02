"""
Evaluación técnica del agente (artículo Technology and Code, v1.1.0).

Mide el ARTEFACTO, no el proceso de pruebas: validez Gherkin, cobertura de
criterios de aceptación, contenido no respaldado, utilidad, estabilidad entre
corridas, desempeño de Vera y de la verificación de alucinaciones, y costo.

Módulos:
    configuraciones  C0-C3 y los envoltorios que las implementan
    corpus           lectura del corpus anonimizado y de la clave privada
    registro         registro JSONL encadenado por hash (cadena de custodia)
    ejecutar         una corrida (historia x configuración x número de corrida)
    gherkin_validez  validez con el parser oficial de Cucumber
    hojas            hojas ciegas para los dos evaluadores (fase 1 y fase 2)
    analisis         concordancia, comparaciones pareadas y tablas del artículo

Protocolo completo y comandos: docs/EVALUACION_TECNICA.md.
"""
