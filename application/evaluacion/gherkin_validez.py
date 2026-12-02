"""
Validez sintáctica de los escenarios con el parser OFICIAL de Cucumber
(paquete `gherkin-official`). No se usa un validador propio: el artículo
afirma "válido según el parser oficial", y eso solo es cierto si se usa ese.

Los casos del agente y los manuales son escenarios sueltos ("Scenario: ..."),
sin cabecera `Feature:`. Para parsearlos se envuelven en una Feature mínima,
que no altera el escenario. Si el texto ya trae `Feature:`, se usa tal cual.
"""

from __future__ import annotations

import re

_TIENE_FEATURE = re.compile(r"^\s*(#.*\n|\s*\n)*\s*(Feature|Característica|Caracteristica|Funcionalidad)\s*:",
                            re.IGNORECASE)
_LANG = re.compile(r"^\s*#\s*language\s*:", re.IGNORECASE)


def _parser():
    try:
        from gherkin.parser import Parser  # paquete gherkin-official
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise RuntimeError(
            "Falta el parser oficial de Cucumber. Instalar con: pip install gherkin-official"
        ) from exc
    return Parser()


_ESCENARIO_ES = re.compile(r"^\s*(Escenario|Esquema del escenario|Antecedentes|Ejemplo)\s*:", re.IGNORECASE | re.MULTILINE)


def envolver(escenario: str) -> str:
    """
    Envuelve en una Feature mínima. Si el escenario está escrito con palabras
    clave en español (los casos manuales históricos pueden estarlo), se declara
    `# language: es`; mezclar idiomas dentro de un escenario sigue siendo inválido,
    como lo sería para Cucumber.
    """
    texto = (escenario or "").strip("\n")
    if _TIENE_FEATURE.match(texto) or _LANG.match(texto):
        return texto + "\n"
    cuerpo = "\n".join("  " + l if l.strip() else l for l in texto.splitlines())
    if _ESCENARIO_ES.search(texto):
        return "# language: es\nCaracterística: evaluacion\n\n" + cuerpo + "\n"
    return "Feature: evaluacion\n\n" + cuerpo + "\n"


def es_valido(escenario: str, parser=None) -> tuple[bool, str]:
    """(válido, motivo). Un escenario sin ningún paso tampoco cuenta como válido."""
    p = parser or _parser()
    try:
        doc = p.parse(envolver(escenario))
    except Exception as exc:  # errores de sintaxis del parser oficial
        return False, str(exc).splitlines()[0][:200]
    feature = doc.get("feature") or {}
    hijos = feature.get("children") or []
    pasos = sum(len((h.get("scenario") or {}).get("steps") or []) for h in hijos)
    if not hijos or pasos == 0:
        return False, "sin escenario o sin pasos"
    return True, ""


_CABECERA = re.compile(
    r"^\s*(Scenario Outline|Scenario Template|Scenario|Example|Esquema del escenario|Escenario|Ejemplo)\s*:",
    re.IGNORECASE | re.MULTILINE)
_PASO_ES = re.compile(r"^\s*(Dado|Dada|Dados|Dadas|Cuando|Entonces)\b", re.MULTILINE)


def armar_caso_manual(titulo: str, pasos: str) -> tuple[str, bool]:
    """
    Xray guarda el título de una prueba Cucumber en un campo aparte y el campo
    de definición solo con los pasos. Para validar el caso como Gherkin se
    reconstruye la cabecera con su título original cuando falta. No se cambia
    ningún paso. Devuelve (texto, si_se_reconstruyo).
    """
    texto = (pasos or "").strip("\n")
    if _CABECERA.search(texto) or _TIENE_FEATURE.match(texto):
        return texto, False
    titulo = " ".join((titulo or "").split()) or "caso manual"
    palabra = "Escenario" if _PASO_ES.search(texto) else "Scenario"
    cuerpo = "\n".join("  " + l if l.strip() else l for l in texto.splitlines())
    return f"{palabra}: {titulo}\n{cuerpo}", True
