"""Corrector automatico de trabajos de grado en espanol (.docx).

Modulos:
    config      - configuracion y diccionarios protegidos
    docx_model  - lectura del documento y edicion segura a nivel de runs
    protect     - deteccion de segmentos protegidos (citas, campos, cifras)
    rules       - reglas linguisticas (ortografia, gramatica, concordancia)
    style       - reglas de redaccion academica (conectores, oraciones largas)
    abstract    - revision del resumen (duplicados)
    formatting  - analisis y uniformidad de formato
    report      - informe de cambios y resumen
    cli         - punto de entrada
"""

__version__ = "1.0.0"
