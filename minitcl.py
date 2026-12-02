# -*- coding: utf-8 -*-
"""Compilador/intérprete de MiniTcl: el programa completo, de punta a punta.

    python minitcl.py programa.tcl            ejecuta el programa
    python minitcl.py programa.tcl --tokens   muestra los tokens (fase 1)
    python minitcl.py programa.tcl --ast      muestra el árbol del parser (fase 2)
    python minitcl.py programa.tcl --nodos    muestra los nodos ejecutables (fase 3)
    python minitcl.py programa.tcl --fuente   muestra el programa con colores
    python minitcl.py -e 'puts [expr {2+3}]'  ejecuta código escrito en la línea

Si la librería rich está instalada, la salida en la terminal sale con colores,
tablas y árboles (pantalla_rich.py). Sin rich, o con --sin-color, sale en texto plano.

Fases:
    1. Análisis léxico       ScriptLexer        texto   -> tokens
    2. Análisis sintáctico   ScriptParser       tokens  -> AST (Script/Command/Word)
    3. Análisis de comandos  analyze_command    AST     -> nodos ejecutables
       y traducción          + Traductor           (valida aridad, cuerpos, condiciones)
    4. Ejecución             Interpreter        nodos   -> salida (tree-walk)

Cada fase reporta sus errores con archivo, línea, columna y una marca ^.
"""
import argparse
import re
import sys
from dataclasses import fields, is_dataclass

import model as M
from model import ParseError, LexError, CommandError
from script_lexer import ScriptLexer
from script_parser import ScriptParser
from traductor import traducir
import interprete as I

try:                                   # salida con colores (opcional)
    import pantalla_rich as R
except ImportError:                    # sin rich: texto plano de siempre
    R = None

COLOR = True                           # se apaga con --sin-color


def fancy(stream=None):
    """Usa rich solo si está instalado y la salida es una terminal de verdad."""
    stream = stream or sys.stdout
    return COLOR and R is not None and hasattr(stream, 'isatty') and stream.isatty()


# ------------------------------------------------------------ diagnósticos
def position(source, offset):
    offset = max(0, min(offset, len(source)))
    line = source.count('\n', 0, offset) + 1
    start = source.rfind('\n', 0, offset) + 1
    end = source.find('\n', offset)
    return line, offset - start + 1, source[start: end if end != -1 else len(source)]


def clean(message):
    # Los módulos del analizador ya agregan "(linea, columna)"; aquí se recalcula
    # sobre el archivo completo, así que se quita esa parte para no duplicarla.
    return re.sub(r'\s*\(linea \d+, columna \d+\)[\s\S]*$', '', message)


def report(kind, message, span, source, filename):
    if fancy(sys.stderr):
        R.report(kind, message, span, source, filename, position)
        return
    if span is None:
        print(f'{filename}: error {kind}: {message}', file=sys.stderr)
        return
    line, col, text = position(source, span.start)
    print(f'{filename}:{line}:{col}: error {kind}: {message}', file=sys.stderr)
    print(f'    {line:>3} | {text}', file=sys.stderr)
    print(f'        | {" " * (col - 1)}^', file=sys.stderr)


# ----------------------------------------------------------- visualización
def show_tokens(tokens, source):
    if fancy():
        R.show_tokens(tokens, source, position)
        return
    print(f'{"lín:col":>8}  {"TOKEN":<9} valor')
    for token in tokens:
        line, col, _ = position(source, token.span.start)
        value = repr(token.value) + (f'  índice={token.index!r}' if token.index else '')
        print(f'{line:>4}:{col:<3}  {token.kind:<9} {value}')


def show_tree(node, indent=0):
    """Árbol del parser en forma compacta (show_ast del taller es muy largo para pantalla)."""
    if fancy() and indent == 0:
        R.show_tree(node)
        return
    pad = '  ' * indent
    if isinstance(node, M.Script):
        print(pad + 'Script')
        for command in node.commands:
            show_tree(command, indent + 1)
    elif isinstance(node, M.Command):
        print(pad + 'Command')
        for word in node.words:
            show_tree(word, indent + 1)
    elif isinstance(node, M.Word):
        if len(node.parts) == 1 and isinstance(node.parts[0], M.Literal):
            print(f'{pad}Word {node.mode}: {node.parts[0].text!r}')
        else:
            print(f'{pad}Word {node.mode}')
            for part in node.parts:
                show_tree(part, indent + 1)
    elif isinstance(node, M.Literal):
        print(f'{pad}Literal {node.text!r}')
    elif isinstance(node, M.Variable):
        print(f'{pad}Variable ${node.name}' + (f'({node.index})' if node.index else ''))
    elif isinstance(node, M.CommandSubstitution):
        print(pad + 'CommandSubstitution [...]')
        for command in node.script.commands:
            show_tree(command, indent + 1)


def _is_node(value):
    return is_dataclass(value) or (isinstance(value, list) and any(is_dataclass(v) for v in value))


def show_nodes(node, indent=0, label=''):
    """Nodos ejecutables que recibe el intérprete (sin los envoltorios Located)."""
    if fancy() and indent == 0 and not label:
        R.show_nodes(node)
        return
    pad = '  ' * indent + (label + ': ' if label else '')
    while isinstance(node, I.Located):        # el envoltorio solo guarda la posición
        node = node.node
    if isinstance(node, list):
        print(pad.rstrip() + (' []' if not node else ''))
        for item in node:
            show_nodes(item, indent + 1)
        return
    if not is_dataclass(node):
        print(pad + repr(node))
        return
    values = {f.name: getattr(node, f.name) for f in fields(node)}
    simple = {k: v for k, v in values.items() if not _is_node(v)}
    print(pad + type(node).__name__ + ''.join(f' {k}={v!r}' for k, v in simple.items()))
    for name, value in values.items():
        if name not in simple:
            show_nodes(value, indent + 1, name)


def header(title):
    if fancy():
        R.header(title)
        return
    print(f'\n── {title} ' + '─' * max(0, 60 - len(title)))


# ------------------------------------------------------------- programa
def compile_and_run(source, filename='<entrada>', show=(), max_steps=1_000_000):
    """Devuelve 0 si todo salió bien, 1 si hubo un error (y lo reporta)."""
    source = source.replace('\r\n', '\n').replace('\r', '\n')

    # Fase 1: léxico
    try:
        tokens = ScriptLexer(source, 0, filename).tokenize()
    except ParseError as error:
        report('léxico', clean(error.message), error.span, source, filename)
        return 1
    if 'tokens' in show:
        header('Fase 1 · tokens')
        show_tokens(tokens, source)

    # Fase 2: sintáctico
    try:
        tree = ScriptParser(tokens).parse()
    except ParseError as error:
        report('sintáctico', clean(error.message), error.span, source, filename)
        return 1
    if 'ast' in show:
        header('Fase 2 · árbol sintáctico (parser)')
        show_tree(tree)

    # Fase 3: análisis de comandos + traducción a nodos del intérprete
    try:
        program = traducir(tree)
    except ParseError as error:
        kind = ('léxico' if isinstance(error, LexError) else
                'semántico' if isinstance(error, CommandError) else 'sintáctico')
        report(kind, clean(error.message), error.span, source, filename)
        return 1
    if 'nodos' in show:
        header('Fase 3 · nodos ejecutables (traductor)')
        show_nodes(program)

    # Fase 4: ejecución
    if show:
        header('Fase 4 · ejecución')
    engine = I.MiniTcl(max_steps=max_steps)
    engine.interpreter.on_output = print       # la salida aparece en vivo
    try:
        engine.run(program)
    except I.MiniTclError as error:
        sys.stdout.flush()
        report('de ejecución', str(error), error.span, source, filename)
        return 1
    except RecursionError:
        report('de ejecución', 'Recursión demasiado profunda', None, source, filename)
        return 1
    return 0


def main(argv=None):
    sys.setrecursionlimit(20000)   # cada llamada Tcl usa varios marcos de Python
    for stream in (sys.stdout, sys.stderr):    # tildes correctas también en Windows
        try:
            stream.reconfigure(encoding='utf-8')
        except Exception:
            pass
    parser = argparse.ArgumentParser(
        prog='minitcl', description='Compilador e intérprete de MiniTcl (Compiladores, UTP).')
    parser.add_argument('archivo', nargs='?', help='programa .tcl a ejecutar')
    parser.add_argument('-e', dest='code', help='código MiniTcl escrito en la línea de comandos')
    parser.add_argument('--tokens', action='store_true', help='mostrar los tokens (fase 1)')
    parser.add_argument('--ast', action='store_true', help='mostrar el árbol sintáctico (fase 2)')
    parser.add_argument('--nodos', action='store_true', help='mostrar los nodos ejecutables (fase 3)')
    parser.add_argument('--todo', action='store_true', help='mostrar las cuatro fases')
    parser.add_argument('--fuente', action='store_true',
                        help='mostrar el programa con colores antes de compilarlo')
    parser.add_argument('--sin-color', action='store_true', help='no usar colores (rich)')
    args = parser.parse_args(argv)

    if args.code is not None:
        source, filename = args.code, '<-e>'
    elif args.archivo:
        try:
            with open(args.archivo, encoding='utf-8') as handle:
                source, filename = handle.read(), args.archivo
        except OSError as error:
            print(f'No se pudo abrir {args.archivo}: {error.strerror}', file=sys.stderr)
            return 2
    else:
        parser.print_help()
        return 2

    global COLOR
    COLOR = not args.sin_color
    if args.fuente:
        header('Programa fuente')
        if fancy():
            R.show_source(source, filename)
        else:
            for number, text in enumerate(source.splitlines(), 1):
                print(f'{number:>4} | {text}')
    show = {name for name in ('tokens', 'ast', 'nodos') if getattr(args, name) or args.todo}
    if args.fuente:
        show.add('fuente')             # para que la salida tenga su encabezado
    return compile_and_run(source, filename, show)


if __name__ == '__main__':
    sys.exit(main())
