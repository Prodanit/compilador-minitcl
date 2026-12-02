# -*- coding: utf-8 -*-
"""Salida con colores para minitcl.py, usando la librería rich.

Es opcional: minitcl.py solo usa este módulo si rich está instalado y la
salida va a una terminal. Si no, imprime el texto plano de siempre (así las
pruebas automáticas ven exactamente la misma salida).
"""
from dataclasses import fields, is_dataclass

from rich import box
from rich.console import Console
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

import model as M
import interprete as I

out = Console(highlight=False)
err = Console(stderr=True, highlight=False)

# Un color por familia de token
TOKEN_STYLE = {
    'TEXT': 'white',
    'VAR': 'bold cyan',
    'BRACED': 'bold magenta',
    'QOPEN': 'yellow', 'QCLOSE': 'yellow',
    'LBRACKET': 'bold green', 'RBRACKET': 'bold green',
    'WS': 'grey50', 'SEP': 'bold red', 'EOF': 'grey50',
}

KIND_STYLE = {
    'léxico': 'bold red',
    'sintáctico': 'bold dark_orange',
    'semántico': 'bold magenta',
    'de ejecución': 'bold bright_red',
}


def header(title):
    out.print()
    out.print(Rule(Text(title, style='bold'), style='magenta', align='left'))


# ------------------------------------------------------------------ fase 1
def show_tokens(tokens, source, position):
    table = Table(box=box.ROUNDED, header_style='bold', show_lines=False)
    table.add_column('lín:col', justify='right', style='grey62')
    table.add_column('TOKEN')
    table.add_column('valor')
    with_index = any(token.index for token in tokens)
    if with_index:
        table.add_column('índice', style='cyan')
    for token in tokens:
        line, col, _ = position(source, token.span.start)
        style = TOKEN_STYLE.get(token.kind, 'white')
        row = [f'{line}:{col}', Text(token.kind, style=style),
               Text(repr(token.value), style=style if token.kind != 'TEXT' else '')]
        if with_index:
            row.append(token.index or '')
        table.add_row(*row)
    out.print(table)


# ------------------------------------------------------------------ fase 2
def _ast_label(node):
    if isinstance(node, M.Script):
        return Text('Script', style='bold magenta')
    if isinstance(node, M.Command):
        return Text('Command', style='bold green')
    if isinstance(node, M.Word):
        label = Text('Word ', style='bold') + Text(node.mode, style='yellow')
        if len(node.parts) == 1 and isinstance(node.parts[0], M.Literal):
            label += Text(': ') + Text(repr(node.parts[0].text), style='white')
        return label
    if isinstance(node, M.Literal):
        return Text('Literal ', style='bold') + Text(repr(node.text))
    if isinstance(node, M.Variable):
        index = f'({node.index})' if node.index else ''
        return Text('Variable ', style='bold') + Text(f'${node.name}{index}', style='cyan')
    if isinstance(node, M.CommandSubstitution):
        return Text('CommandSubstitution ', style='bold') + Text('[...]', style='green')
    return Text(type(node).__name__)


def _ast_children(node):
    if isinstance(node, M.Script):
        return node.commands
    if isinstance(node, M.Command):
        return node.words
    if isinstance(node, M.Word):
        if len(node.parts) == 1 and isinstance(node.parts[0], M.Literal):
            return ()
        return node.parts
    if isinstance(node, M.CommandSubstitution):
        return node.script.commands
    return ()


def _add_ast(tree, node):
    branch = tree.add(_ast_label(node))
    for child in _ast_children(node):
        _add_ast(branch, child)


def show_tree(node):
    tree = Tree(_ast_label(node), guide_style='grey50')
    for child in _ast_children(node):
        _add_ast(tree, child)
    out.print(tree)


# ------------------------------------------------------------------ fase 3
def _is_node(value):
    return is_dataclass(value) or (isinstance(value, list) and any(is_dataclass(v) for v in value))


def _unwrap(node):
    while isinstance(node, I.Located):      # el envoltorio solo guarda la posición
        node = node.node
    return node


def _node_label(node, field=''):
    label = Text(f'{field}: ', style='grey62') if field else Text()
    if isinstance(node, list):
        return label + Text('[]' if not node else 'lista', style='grey62')
    if not is_dataclass(node):
        return label + Text(repr(node), style='white')
    label += Text(type(node).__name__, style='bold cyan')
    for f in fields(node):
        value = getattr(node, f.name)
        if not _is_node(value):
            label += Text(f' {f.name}=', style='grey62') + Text(repr(value), style='yellow')
    return label


def _add_node(tree, node, field=''):
    node = _unwrap(node)
    branch = tree.add(_node_label(node, field))
    if isinstance(node, list):
        for item in node:
            _add_node(branch, item)
    elif is_dataclass(node):
        for f in fields(node):
            value = getattr(node, f.name)
            if _is_node(value):
                _add_node(branch, value, f.name)


def show_nodes(node):
    node = _unwrap(node)
    tree = Tree(_node_label(node), guide_style='grey50')
    if isinstance(node, list):
        for item in node:
            _add_node(tree, item)
    elif is_dataclass(node):
        for f in fields(node):
            value = getattr(node, f.name)
            if _is_node(value):
                _add_node(tree, value, f.name)
    out.print(tree)


# ------------------------------------------------------------------ errores
def report(kind, message, span, source, filename, position):
    style = KIND_STYLE.get(kind, 'bold red')
    if span is None:
        err.print(Text.assemble((f'{filename}: ', 'bold'), (f'error {kind}: ', style), message),
                  soft_wrap=True)
        return
    line, col, text = position(source, span.start)
    err.print(Text.assemble((f'{filename}:{line}:{col}: ', 'bold'), (f'error {kind}: ', style), message),
              soft_wrap=True)
    code = Syntax('', 'tcl', theme='monokai').highlight(text)
    code.rstrip()
    err.print(Text(f'    {line:>3} | ', style='grey50') + code, soft_wrap=True)
    err.print(Text('        | ', style='grey50') + Text(' ' * (col - 1) + '^', style=style),
              soft_wrap=True)


# ------------------------------------------------------------------ fuente
def show_source(source, filename):
    out.print(Syntax(source, 'tcl', theme='monokai', line_numbers=True, word_wrap=True))
