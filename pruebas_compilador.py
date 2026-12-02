# -*- coding: utf-8 -*-
"""Pruebas de punta a punta: texto fuente -> salida (o error con fase y línea)."""
import contextlib
import io
import os
import sys

sys.setrecursionlimit(20000)   # igual que minitcl.py: la recursión Tcl usa varios marcos de Python

from minitcl import compile_and_run

HERE = os.path.dirname(os.path.abspath(__file__))


def run(source, name='<prueba>'):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = compile_and_run(source, name)
    return code, out.getvalue().splitlines(), err.getvalue()


def example(filename):
    with open(os.path.join(HERE, 'ejemplos', filename), encoding='utf-8') as handle:
        return run(handle.read(), filename)


# (nombre, fuente o archivo, salida esperada, error esperado: (tipo, línea) o None)
CASES = [
    # Programas de aceptación del cuaderno del analizador (sección 15)
    ('A factorial recursivo', 'A_factorial.tcl', ['720'], None),
    ('B estadísticas',        'B_estadisticas.tcl', ['Promedio: 18.0'], None),
    ('C histograma',          'C_histograma.tcl', ['3'], None),
    ('D for, arreglo, catch', 'D_for_arreglo_catch.tcl',
     ['0', '1', '9', '16', '1: División por cero', '9'], None),
    ('demo de la exposición', 'demo.tcl',
     ['Hola, Compiladores', 'doble=8', '-3 es negativo', '0 es cero', '7 es positivo',
      'vuelta 1', 'vuelta 2', 'vuelta 3', 'fib(10) = 55'], None),

    # Un error por fase
    ('error léxico',      'error_1_lexico.tcl', [], ('léxico', 3)),
    ('error sintáctico',  'error_2_sintactico.tcl', [], ('sintáctico', 3)),
    ('error semántico',   'error_3_semantico.tcl', [], ('semántico', 3)),
    ('error de ejecución', 'error_4_ejecucion.tcl', ['Promedio 1: 4.0'], ('de ejecución', 7)),

    # Casos puntuales
    ('comillas con [expr]', 'set x 4; puts "doble=[expr {$x * 2}]"', ['doble=8'], None),
    ('if/elseif/else', 'set n 5\nif {$n < 0} {puts neg} elseif {$n == 0} {puts cero} else {puts pos}',
     ['pos'], None),
    ('while + continue', 'set i 0\nwhile {$i < 5} {incr i; if {$i % 2} {continue}; puts $i}', ['2', '4'], None),
    ('for: break en el incremento',
     'for {set i 0} {1} {incr i; if {$i == 3} {break}} {puts $i}', ['0', '1', '2'], None),
    ('perfil: cuerpo de if sin llaves', 'if {1} puts', [], ('semántico', 1)),
    ('foreach sobre texto', 'foreach x {a b c} {puts $x}', ['a', 'b', 'c'], None),
    ('arreglo con índice variable', 'set k 2; set a($k) hola; puts $a(2)', ['hola'], None),
    ('incr con cantidad', 'set x 10; incr x 5; puts $x', ['15'], None),
    ('append', 'set s ab; append s cd ef; puts $s', ['abcdef'], None),
    ('listas', 'set l [list 1 "a b" 3]; puts [llength $l]; puts [lindex $l 1]; puts $l',
     ['3', 'a b', '1 {a b} 3'], None),
    ('lappend crea la lista', 'lappend l x; lappend l y; puts $l', ['x y'], None),
    ('criba con lset', 'criba.tcl', ['2 3 5 7 11 13 17 19 23 29'], None),
    ('lset reemplaza', 'set l {a b c}; lset l 1 X; puts $l', ['a X c'], None),
    ('lset fuera de rango', 'set l {a b}\nlset l 5 X', [], ('de ejecución', 2)),
    ('join', 'puts [join [list a b c] ,]; puts [join {1 2 3}]', ['a,b,c', '1 2 3'], None),
    ('split con separador', 'puts [llength [split a,b,c ,]]', ['3'], None),
    ('string', 'puts [string toupper hola]; puts [string length hola]', ['HOLA', '4'], None),
    ('eq y == con texto', 'puts [expr {"a" eq "a"}]; set s x; puts [expr {$s == "x"}]', ['1', '1'], None),
    ('catch sin error', 'puts [catch {expr {1+1}} r]; puts $r', ['0', '2'], None),
    ('error propio + catch', 'puts [catch {error "malo"} m]; puts $m', ['1', 'malo'], None),
    ('aislamiento de variables', 'set x 9; proc p {x} {incr x}; p 1; puts $x', ['9'], None),
    ('cortocircuito', 'puts [expr {0 && $nada}]', ['0'], None),

    ('variable inexistente', 'puts $nada', [], ('de ejecución', 1)),
    ('proc no definido', 'set a 1\nnada 1', [], ('de ejecución', 2)),
    ('aridad de proc', 'proc f {a b} {}\nf 1', [], ('de ejecución', 2)),
    ('break fuera de ciclo', 'break', [], ('de ejecución', 1)),
    ('ciclo infinito', 'while {1} {}', [], ('de ejecución', 1)),
    ('recursión infinita', 'proc f {} {f}\nf', [], ('de ejecución', 1)),
    ('error en cuerpo anidado', 'while {1} {\n  if {1} {\n    puts [expr {2 +}]\n  }\n}', [], ('sintáctico', 3)),
    ('comando con argumentos de más', 'set x 1 2', [], ('semántico', 1)),
    ('$ sin nombre', 'puts $', [], ('léxico', 1)),
    ('corchete sin cerrar', 'puts [expr {1}', [], ('sintáctico', 1)),
    ('nombre de comando calculado', 'set c puts; $c hola', [], ('semántico', 1)),
]


def main():
    ok = 0
    for name, source, expected, error in CASES:
        code, output, err = example(source) if source.endswith('.tcl') else run(source)
        problems = []
        if output != expected:
            problems.append(f'salida {output!r} != {expected!r}')
        if error is None and code != 0:
            problems.append('error inesperado: ' + err.strip().splitlines()[0])
        if error is not None:
            kind, line = error
            first = err.strip().splitlines()[0] if err.strip() else ''
            if code == 0 or f'error {kind}:' not in first or f':{line}:' not in first:
                problems.append(f'se esperaba error {kind} en línea {line}; llegó: {first!r}')
        if problems:
            print(f'  FALLA {name}: ' + '; '.join(problems))
        else:
            ok += 1
            print(f'  OK    {name}')
    print(f'\nRESULTADO: {ok}/{len(CASES)} pruebas del compilador')
    return 0 if ok == len(CASES) else 1


if __name__ == '__main__':
    raise SystemExit(main())
