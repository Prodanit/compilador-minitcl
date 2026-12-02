# Compilador de MiniTcl

Proyecto final de Compiladores (IS753, UTP), hecho por Valentina Lasprilla, Juan David Cortés Morales y Sebastián Prada Valencia.

Recibe un programa `.tcl` y hace cuatro cosas:
1. Lo convierte en **tokens**.
2. Revisa que los tokens estén **en el orden debido**.
3. **Informa los errores** con su línea y columna.
4. **Ejecuta** las instrucciones.

Une en un solo programa los talleres del semestre:

| Fase | Módulo | Viene de |
|---|---|---|
| 1. Análisis léxico (texto → tokens) | `script_lexer.py`, `expr_lexer.py` | Talleres *Lexer* y *Comando expr* |
| 2. Análisis sintáctico (tokens → árbol) | `script_parser.py` (descendente recursivo), `expr_parser.py` (LALR(1) con SLY) | Taller *Analizador sintáctico* |
| 3. Análisis de comandos y traducción (árbol → nodos ejecutables) | `command_analyzer.py` + **`traductor.py`** | Taller *Analizador sintáctico* + **nuevo** |
| 4. Ejecución (tree-walk con Visitor `multimeta`) | `interprete.py` | Taller *Intérprete 70/30* (E1–E6) |
| Programa principal | **`minitcl.py`** | **nuevo** |

## Instalación

```bash
pip install -r requirements.txt     # sly, multimethod y rich; requiere Python 3.10+
```

`rich` es opcional: si está instalado, la salida en la terminal sale con colores, la tabla de tokens con bordes y los árboles con ramas (`pantalla_rich.py`). Sin rich, o con `--sin-color`, sale el mismo texto plano de siempre. Las pruebas no dependen de rich.

## Uso

```bash
python minitcl.py ejemplos/A_factorial.tcl            # ejecutar
python minitcl.py ejemplos/A_factorial.tcl --tokens   # ver los tokens
python minitcl.py ejemplos/A_factorial.tcl --ast      # ver el árbol del parser
python minitcl.py ejemplos/A_factorial.tcl --nodos    # ver los nodos que recibe el intérprete
python minitcl.py ejemplos/A_factorial.tcl --todo     # las cuatro fases
python minitcl.py ejemplos/demo.tcl --fuente          # el programa con colores y luego su salida
python minitcl.py -e 'puts [expr {2 + 3 * 4}]'        # código directo
python pruebas.py                                     # todas las pruebas
```

Si hay un error, el compilador dice en qué fase ocurrió y señala el lugar:

```
ejemplos/error_2_sintactico.tcl:3:10: error sintáctico: Fin inesperado de expresión
      3 | if {$x > } {
        |          ^
```

| Tipo de error | Lo detecta | Ejemplo |
|---|---|---|
| léxico | el lexer | `set l {a b` (llave sin cerrar), `puts $` |
| sintáctico | el parser o la gramática de `expr` | `if {$x > } {...}`, `puts [expr {1}` |
| semántico | el análisis de comandos | `while {$i < 3}` sin cuerpo, `set x 1 2` |
| de ejecución | el intérprete | división por cero, variable inexistente, `break` fuera de un ciclo |

Todos los errores, menos los de ejecución, se detectan **antes de ejecutar**: los cuerpos de `while`, `proc`, etc. se analizan durante la traducción.

## Ejemplos (`ejemplos/`)

- `A_factorial.tcl`, `B_estadisticas.tcl`, `C_histograma.tcl` y `D_for_arreglo_catch.tcl`: son los programas de aceptación de la sección 15 del cuaderno del analizador. Dan `720`, `Promedio: 18.0`, `3` y `0 1 9 16 / 1: División por cero / 9`.
- `doble.tcl`: dos líneas con `[expr]` dentro de comillas, para ver los tokens y el árbol.
- `demo.tcl`: un recorrido por el lenguaje para la exposición.
- `error_1_lexico.tcl` … `error_4_ejecucion.tcl`: un error de cada fase.

## Comandos soportados

`set`, `unset`, `incr`, `append`, `puts`, `expr`, `if/elseif/else`, `while`, `for`, `foreach`, `proc`, `return`, `break`, `continue`, `catch`, `error`, `list`, `llength`, `lindex`, `lappend`, `split`, `dict create|get|exists|set`, `string length|toupper|tolower|compare`. También acepta arreglos `a(i)` y llamadas a procedimientos propios.

Fuera del alcance: `global` y los nombres de comando calculados (`$cmd args`), por el perfil estático del curso. Tampoco hay parámetros por defecto.

## Qué se cambió respecto a las entregas

- **Lexer**: `"x=[expr {$x*2}]"` fallaba, porque el `[` dentro de comillas no salía del modo comillas. Ahora una pila de modos lo resuelve. Las 34 pruebas originales siguen pasando.
- **Errores**: `LexError` y `CommandError` (subclases de `ParseError`) permiten saber qué fase falló.
- **Intérprete**: ahora acepta números escritos como texto (`"5"`), imprime las listas como Tcl (`1 {a b} 3`) y compara texto con `==`. `For` maneja `break` y `continue` dentro del incremento (contrato E4). Se agregaron nodos nuevos para listas, `dict`, `catch`, `error` y `Located`, que guarda la línea de cada comando. Las 31 pruebas del taller, las 4 de integración y las 6 propias siguen pasando.
- **Traductor** (nuevo): pasa del árbol estructural del parser (`Script/Command/Word`) a los nodos con significado del intérprete (`Assign`, `While`, `Call`…). Es la respuesta a la pregunta 8 del taller del intérprete.
