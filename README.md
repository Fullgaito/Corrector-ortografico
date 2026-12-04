# Corrector de trabajos de grado (.docx)

Revisa y corrige automáticamente un trabajo de grado en español: ortografía,
gramática, concordancia, redacción académica y uniformidad de formato.
**El archivo original nunca se modifica**: se trabaja siempre sobre una copia.

> Toda la salida es un **borrador de apoyo**. Requiere validación humana antes
> de usarse (HITL). La herramienta no valida contenido científico.

---

## 1. Instalación

```powershell
python -m pip install -r requirements.txt
```

Dependencias obligatorias: `python-docx` (edición a nivel de *runs*) y
`openpyxl` (informe `.xlsx`; si falta, el informe se emite en `.csv`).

Instalación como comando (opcional):

```powershell
python -m pip install -e .
```

Dependencias opcionales:

```powershell
python -m pip install language-tool-python   # motor gramatical externo (requiere Java 8+)
python -m pip install anthropic              # revisión asistida por LLM (opt-in)
python -m pip install PyYAML                 # configuración en .yaml
python -m pip install pytest                 # pruebas
```

## 2. Uso

### Forma sencilla: `ejecutar.py` (sin escribir comandos)

Abre `ejecutar.py`, pega la ruta de tu documento en la primera variable y guarda:

```python
ARCHIVO = r"C:\Users\TuUsuario\Downloads\tesis.docx"
CARPETA_SALIDA = r".\salida"
SOLO_ANALIZAR = True       # False para generar el documento corregido
```

Después ejecuta siempre lo mismo:

```powershell
python ejecutar.py
```

En la misma zona de configuración del archivo puedes ajustar qué se corrige,
los términos protegidos, el umbral de oración larga y las reglas desactivadas.
Si la ruta está mal o el archivo no existe, el script lo dice y no hace nada.

### Forma avanzada: línea de comandos

```powershell
python -m corrector_tfg tesis.docx -o salida
```

```powershell
python -m corrector_tfg tesis.docx -o salida --analizar
```

```powershell
python -m corrector_tfg tesis.docx -o salida --config ejemplos/config_ejemplo.json --log ejecucion.log
```

```powershell
python -m corrector_tfg tesis.docx -o salida --sin-formato --max-palabras-oracion 40 --terminos "Universidad X" "Proyecto Aurora"
```

Si se instaló con `pip install -e .`, el comando equivalente es `corrector-tfg tesis.docx -o salida`.

### Opciones principales

| Opción | Efecto |
|---|---|
| `-o, --salida` | Carpeta de salida (por defecto `./salida`) |
| `--sufijo` | Sufijo del documento corregido (`_corregido`) |
| `--analizar` / `--dry-run` | Modo análisis: no modifica nada, solo informa |
| `--sin-formato` | No uniforma el formato |
| `--sin-lenguaje` | No aplica corrección lingüística |
| `--sin-resumen` | Omite la revisión específica del resumen |
| `--max-palabras-oracion` | Umbral de oración extensa (45) |
| `--terminos` | Términos/nombres propios adicionales protegidos |
| `--config` | Configuración `.json` / `.yaml` |
| `--languagetool` | Activa LanguageTool (opcional) |
| `--llm` | Activa revisión asistida por LLM (opcional) |
| `--log`, `-v` | Registro de ejecución |

### Ejemplo reproducible

```powershell
python ejemplos/generar_ejemplo.py ejemplos/trabajo_ejemplo.docx
```

```powershell
python -m corrector_tfg ejemplos/trabajo_ejemplo.docx -o salida
```

## 3. Archivos de salida

| Archivo | Contenido |
|---|---|
| `<nombre>_corregido.docx` | Copia corregida (el original queda intacto) |
| `<nombre>_informe_cambios.xlsx` | Hojas *Cambios*, *Formato*, *Perfiles de formato* y *Resumen* |
| `<nombre>_resumen.txt` | Conteo por categoría y limitaciones detectadas |

Columnas del informe: `seccion`, `ambito`, `ubicacion`, `indice_parrafo`,
`tabla`, `celda`, `offset`, `texto_original`, `texto_corregido`, `categoria`,
`motivo`, `regla`, `estado` (**aplicado** / **requiere revision**), `contexto`.

**No se inventan números de página**: `python-docx` no pagina el documento. La
ubicación se expresa por sección, índice de párrafo y tabla/celda.

## 4. Qué corrige

### Corrección automática (alta confianza)

| Regla | Ejemplo |
|---|---|
| `GRA-001` | «…otros asistentes **son utilizan**» → «**se utilizan**» |
| `GRA-002` | «dificulta la trazabilidad **y generar** riesgos» → «**y genera** riesgos» |
| `GRA-003` | «La propuesta **aporte** una síntesis» → «La propuesta **aporta**…» |
| `GRA-004/005` | Concordancia de género determinante–sustantivo |
| `PRE-001` | «**Con base a**» / «en base a» → «**Con base en**» |
| `PRE-002/003` | «de acuerdo a» → «de acuerdo con»; «en relación a» → «en relación con» |
| `PRE-004` | «practicas **relacionadas a** la gobernanza» → «**relacionadas con**» |
| `ORT-001/002` | Tildes ausentes y erratas frecuentes |
| `ESP-001…006` | Espacios dobles, espacio antes de coma, falta de espacio tras punto |
| `REP-001/002` | Palabras y fragmentos repetidos accidentalmente |
| `EST-001` | «el **proceso donde** participaron» → «el proceso **en el que**…» |
| `EST-003` | División de oraciones largas en conectores (`, sin embargo,` → `. Sin embargo,`) |
| `RES-001` | Frase duplicada e **incompleta** del resumen: se elimina la versión truncada |

### Solo sugerencia (no se aplica)

- Registro poco académico (`REG-*`): «hoy en día», «yo creo», «bastante», «etc.».
- «relacionado **al**» (`PRE-005`), «diferente a» (`PRE-006`).
- «donde» con antecedente no verificado (`EST-002`).
- Posible discordancia de número (`GRA-006`).
- Oraciones largas sin punto de corte seguro.
- Duplicados cuya reconstrucción exigiría información ausente.
- Todo lo propuesto por LanguageTool o por el LLM.

### Lo que nunca se toca

- Cifras, porcentajes, años y versiones (se verifica que la corrección no altere dígitos).
- Citas textuales entre comillas (« », “ ”, " ").
- Citas en texto `(Autor, 2023)` y narrativas `Autor (2023)`.
- Campos de Word: **Mendeley/Zotero** (`fldChar`/`instrText`), referencias
  cruzadas, TOC, numeración de figuras, controles de contenido (`sdt`).
- Hipervínculos (texto y destino) e imágenes.
- Secciones de **Referencias / Bibliografía / Anexos** (configurable).
- Terminología protegida: «inteligencia artificial generativa», «IAG», «SDLC»,
  «framework», «gobernanza», «equipos ágiles», más los términos del usuario.
- Negritas, cursivas, subrayados, color, saltos de sección y numeración.

En **objetivos, metodología, resultados, discusión y conclusiones** solo se
aplican correcciones normativas que no alteran el significado (ortografía,
espaciado, régimen preposicional). No se reescribe la redacción ni el estilo.

## 5. Uniformidad de formato

No se impone ninguna norma externa. El procedimiento es:

1. Se clasifica cada párrafo por **función**: `cuerpo`, `titulo_1..9`, `lista`,
   `cita`, `pie_figura`, `tabla`, `referencia`, `encabezado`, `pie`, `nota`.
2. Para cada clase se calcula el **valor dominante** de fuente, tamaño,
   alineación, sangrías, interlineado y espaciado anterior/posterior,
   resolviendo la herencia párrafo → estilo → estilo base.
3. Si una clase tiene ≥ 3 párrafos y un valor supera el umbral de dominancia
   (`0.60` por defecto), ese valor se toma como referencia y solo se ajustan
   los párrafos divergentes. Si no hay valor dominante, **no se uniforma** y se
   registra la limitación.
4. El usuario puede fijar el perfil de cada clase en la configuración
   (`perfiles_formato`), que tiene prioridad sobre el valor deducido.

Las diferencias legítimas entre clases se conservan porque cada clase se
normaliza por separado. El texto nunca se reescribe mediante `paragraph.text`:
las sustituciones se aplican sobre los elementos `<w:t>` individuales, y una
coincidencia repartida entre varios *runs* se escribe en el primero conservando
su formato.

## 6. Motores opcionales

### LanguageTool (`--languagetool`)

Limitaciones reales:

- Requiere **Java 8+**; la primera ejecución descarga ~200 MB.
- La cobertura gramatical en español es **notablemente menor** que en inglés:
  acierta en ortografía, tildes y concordancia simple, pero falla con
  subordinadas largas y con terminología técnica.
- Desconoce el contexto académico del trabajo.

Por eso sus propuestas se registran **siempre como sugerencias**.

### LLM externo (`--llm`)

- Desactivado por defecto; se activa de forma explícita.
- La credencial se lee **exclusivamente** de la variable de entorno
  `ANTHROPIC_API_KEY` (configurable). Nunca se escribe en código ni en la configuración.
- El modelo debe citar literalmente el fragmento a cambiar; si no coincide con
  el texto, la propuesta se descarta.
- Todas sus propuestas quedan como **requiere revision**.

```powershell
$env:ANTHROPIC_API_KEY = "<su-clave>"
```

```powershell
python -m corrector_tfg tesis.docx -o salida --llm
```

El **modo por defecto funciona completamente en local**, sin red ni Java.

## 7. Pruebas

```powershell
python -m pytest -q
```

48 pruebas que cubren: los casos de corrección exigidos, la conservación de los
usos válidos en otros contextos («busca que la propuesta **aporte** valor»,
«permite documentar **y generar** evidencia», «relacionadas **con** el SDLC»,
«el país **donde** operan»), la preservación de negritas, tablas,
hipervínculos, campos bibliográficos, listas y títulos, que el original queda
intacto, que el `.docx` de salida se abre correctamente, el modo análisis y la
**idempotencia** (una segunda ejecución no repite cambios).

## 8. Estructura

```
corrector_tfg/
  config.py       configuración, diccionarios y secciones
  docx_model.py   recorrido del documento y edición segura por runs
  protect.py      protección de citas, cifras, campos y terminología
  rules.py        reglas ortográficas, gramaticales y de concordancia
  style.py        "donde", oraciones largas
  abstract.py     repeticiones y revisión del resumen
  formatting.py   análisis y uniformidad de formato
  engines.py      LanguageTool y LLM (opcionales)
  report.py       informe .xlsx/.csv y resumen
  corrector.py    orquestación
  cli.py          línea de comandos
ejecutar.py       ejecución con la ruta configurada dentro del archivo
ejemplos/         generador de documento de prueba y configuración de ejemplo
tests/            pruebas unitarias y de integración
```

## 9. Limitaciones conocidas

- No calcula páginas ni índices; no renumera figuras ni tablas.
- No corrige archivos `.doc` ni `.pdf` (solo `.docx`).
- El diccionario de tildes es curado y conservador: palabras ambiguas
  («mas/más», «solo/sólo», «practica/práctica», «echo/hecho») no se tocan.
- La detección de secciones depende de que los títulos usen estilos de título.
  Si el documento no los usa, se tratará todo como cuerpo y se registrará en el
  resumen.
- Los comentarios de Word y el control de cambios no se procesan.
- La división de oraciones largas solo actúa en conectores adverbiales seguros;
  el resto se deja como sugerencia.
