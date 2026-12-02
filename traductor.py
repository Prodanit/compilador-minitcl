# -*- coding: utf-8 -*-
"""Traductor (el "puente"): AST del parser  ->  nodos ejecutables del intérprete.

El parser produce un árbol ESTRUCTURAL: Script -> Command -> Word -> partes.
Ese árbol no sabe qué significa "while" o "set"; solo sabe que hay palabras.
El intérprete del taller, en cambio, recibe nodos con SIGNIFICADO:
Assign, While, If, Call...

Este módulo recorre el árbol del parser y, comando por comando, decide qué
nodo del intérprete le corresponde. Es la respuesta a la pregunta 8 del
taller: "¿cómo adaptaría el AST de su proyecto a estos nodos?".

Todo se traduce ANTES de ejecutar: si un cuerpo de while tiene un error, se
informa sin haber ejecutado nada. El intérprete nunca recibe texto fuente.
"""
import re

import model as M
import interprete as I
from model import CommandError
from command_analyzer import analyze_command, _literal_word_text, _braced_content, _is_literal_word

_NAME = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?', re.S)


def constant(text):
    """'42' -> 42, '2.5' -> 2.5; el resto queda como texto.
    Solo convierte si al imprimir el número se recupera el mismo texto
    (así '007' o '1.50' no cambian)."""
    try:
        value = I.number(text)
    except I.MiniTclError:
        return text
    return value if I.to_text(value) == text else text


class Traductor:

    # ------------------------------------------------------------ scripts
    def script(self, script: M.Script) -> I.Block:
        return I.Block([self.command(c) for c in script.commands])

    def command(self, command: M.Command):
        # 1) analyze_command (entrega del analizador sintáctico) valida la
        #    forma del comando y vuelve a analizar cuerpos y condiciones.
        analysis = analyze_command(command)
        # 2) Se elige el nodo del intérprete según el nombre del comando.
        handler = getattr(self, 'cmd_' + analysis.name, None)
        node = handler(analysis) if handler else self.call(analysis)
        # 3) Located recuerda la posición para los errores de ejecución.
        return I.Located(node, command.span)

    # -------------------------------------------------------------- palabras
    def word(self, word: M.Word):
        """Una palabra es un VALOR: texto, variable, [comando] o su concatenación."""
        if word.mode == 'braced':                  # {...}: texto literal, sin sustituciones
            return I.Literal(constant(word.parts[0].text))
        if not word.parts:                         # ""
            return I.Literal('')
        if len(word.parts) == 1:
            part = word.parts[0]
            if isinstance(part, M.Literal):
                return I.Literal(constant(part.text))
            return self.part(part)
        return I.Join([self.part(p) for p in word.parts])   # "x=$x" -> Join

    def part(self, part):
        if isinstance(part, M.Literal):
            return I.Literal(part.text)
        if isinstance(part, M.Variable):
            if part.index is None:
                return I.Var(part.name)
            return I.ArrayGet(part.name, I.Literal(part.index))
        if isinstance(part, M.CommandSubstitution):
            return self.script(part.script)        # [cmd] -> Block: vale su último resultado
        raise CommandError(f'Parte de palabra desconocida: {type(part).__name__}', part.span)

    def target(self, word: M.Word, role: str, allow_index=True):
        """Nombre que recibe una asignación: 'x' o 'a(3)' o 'a($i)'.
        Devuelve (nombre, nodo_indice | None)."""
        parts = word.parts
        if word.mode == 'bare' and parts and all(isinstance(p, M.Literal) for p in parts):
            match = _NAME.fullmatch(''.join(p.text for p in parts))
            if match:
                name, index = match.groups()
                if index is not None and not allow_index:
                    raise CommandError(f'{role} no puede ser un elemento de arreglo', word.span)
                return name, (None if index is None else I.Literal(index))
        if (allow_index and word.mode == 'bare' and len(parts) >= 2
                and isinstance(parts[0], M.Literal) and isinstance(parts[-1], M.Literal)
                and parts[-1].text.endswith(')')):
            match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\((.*)', parts[0].text, re.S)
            if match:
                name, first = match.groups()
                pieces = ([I.Literal(first)] if first else []) + \
                         [self.part(p) for p in parts[1:-1]] + \
                         ([I.Literal(parts[-1].text[:-1])] if parts[-1].text[:-1] else [])
                return name, I.Join(pieces)
        raise CommandError(f'{role} debe ser un nombre de variable escrito literalmente', word.span)

    # ----------------------------------------------------------- expresiones
    def expr(self, node):
        """AST de expresiones (SLY) -> nodos del intérprete."""
        if isinstance(node, M.Constant):
            return I.Literal(int(node.value) if isinstance(node.value, bool) else node.value)
        if isinstance(node, M.VariableExpr):
            return I.Var(node.variable.name)
        if isinstance(node, M.SubstitutionExpr):
            return self.script(node.script)
        if isinstance(node, M.Unary):
            return I.Unary(node.operator, self.expr(node.operand))
        if isinstance(node, M.Binary):
            if node.operator in ('eq', 'ne'):
                return I.StrCompare(node.operator, self.expr(node.left), self.expr(node.right))
            return I.Binary(node.operator, self.expr(node.left), self.expr(node.right))
        raise CommandError(f'Expresión desconocida: {type(node).__name__}', node.span)

    # -------------------------------------------------------------- ayudas
    @staticmethod
    def arity(a, low, high, usage):
        n = len(a.arguments)
        if n < low or (high is not None and n > high):
            raise CommandError(f'Uso: {usage}', a.command.span)

    def words(self, arguments):
        return [self.word(arg.word) for arg in arguments]

    # ------------------------------------------------------------ comandos
    def call(self, a):                      # procedimiento definido con proc
        return I.Call(a.name, self.words(a.arguments))

    def cmd_set(self, a):
        self.arity(a, 1, 2, 'set nombre ?valor?')
        name, index = self.target(a.arguments[0].word, 'El nombre de set')
        if len(a.arguments) == 1:           # set x  -> leer
            return I.Var(name) if index is None else I.ArrayGet(name, index)
        value = self.word(a.arguments[1].word)
        return I.Assign(name, value) if index is None else I.ArraySet(name, index, value)

    def cmd_unset(self, a):
        self.arity(a, 1, 1, 'unset nombre')
        name, _ = self.target(a.arguments[0].word, 'El nombre de unset', allow_index=False)
        return I.Unset(name)

    def cmd_incr(self, a):
        self.arity(a, 1, 2, 'incr nombre ?cantidad?')
        name, index = self.target(a.arguments[0].word, 'El nombre de incr')
        amount = self.word(a.arguments[1].word) if len(a.arguments) == 2 else I.Literal(1)
        if index is None:                   # incr i  ==  set i [expr {$i + 1}]
            return I.Assign(name, I.Binary('+', I.Var(name), amount))
        return I.ArraySet(name, index, I.Binary('+', I.ArrayGet(name, index), amount))

    def cmd_append(self, a):
        self.arity(a, 2, None, 'append nombre valor ?valor ...?')
        name, _ = self.target(a.arguments[0].word, 'El nombre de append', allow_index=False)
        return I.Assign(name, I.Join([I.Var(name)] + self.words(a.arguments[1:])))

    def cmd_puts(self, a):
        args = a.arguments
        if args and _is_literal_word(args[0].word, '-nonewline'):
            args = args[1:]
        if len(args) != 1:
            raise CommandError('Uso: puts ?-nonewline? texto', a.command.span)
        return I.Print(self.word(args[0].word))

    def cmd_expr(self, a):
        return self.expr(a.arguments[0].expression)

    def cmd_if(self, a):
        args, i, branches, else_script = a.arguments, 1, [], None
        if i < len(args) and _is_literal_word(args[i].word, 'then'):
            i += 1
        branches.append((args[0].expression, args[i].script))
        i += 1
        while i < len(args):
            keyword = _literal_word_text(args[i].word, 'La rama de if')
            i += 1
            if keyword == 'elseif':
                cond = args[i].expression
                i += 1
                if _is_literal_word(args[i].word, 'then'):
                    i += 1
                branches.append((cond, args[i].script))
            else:                           # else
                else_script = args[i].script
            i += 1
        # if/elseif/else -> If anidados:  If(c1, b1, Block([If(c2, b2, else)]))
        else_block = self.script(else_script) if else_script else I.Block([])
        node = None
        for cond, body in reversed(branches):
            node = I.If(self.expr(cond), self.script(body), else_block)
            else_block = I.Block([node])
        return node

    def cmd_while(self, a):
        cond, body = a.arguments
        return I.While(self.expr(cond.expression), self.script(body.script))

    def cmd_for(self, a):
        init, cond, step, body = a.arguments
        return I.For(self.script(init.script), self.expr(cond.expression),
                     self.script(step.script), self.script(body.script))

    def cmd_foreach(self, a):
        var, values, body = a.arguments
        name, _ = self.target(var.word, 'La variable de foreach', allow_index=False)
        return I.Foreach(name, I.ToList(self.word(values.word)), self.script(body.script))

    def cmd_proc(self, a):
        name_word, params_word, body = a.arguments
        name = _literal_word_text(name_word.word, 'El nombre del procedimiento')
        params, _, _ = _braced_content(params_word.word, 'Los parámetros de proc')
        return I.Proc(name, params.split(), self.script(body.script))

    def cmd_return(self, a):
        self.arity(a, 0, 1, 'return ?valor?')
        return I.Return(self.word(a.arguments[0].word) if a.arguments else I.Literal(''))

    def cmd_break(self, a):
        self.arity(a, 0, 0, 'break')
        return I.Break()

    def cmd_continue(self, a):
        self.arity(a, 0, 0, 'continue')
        return I.Continue()

    def cmd_catch(self, a):
        var = None
        if len(a.arguments) == 2:
            var, _ = self.target(a.arguments[1].word, 'La variable de catch', allow_index=False)
        return I.Catch(self.script(a.arguments[0].script), var)

    def cmd_error(self, a):
        self.arity(a, 1, 1, 'error mensaje')
        return I.Raise(self.word(a.arguments[0].word))

    def cmd_global(self, a):
        raise CommandError('global está fuera del alcance: cada procedimiento solo ve su marco local',
                           a.command.span)

    # --------------------------------------------------- listas y datos
    def cmd_list(self, a):
        return I.ListExpr(self.words(a.arguments))

    def cmd_llength(self, a):
        self.arity(a, 1, 1, 'llength lista')
        return I.Llength(self.word(a.arguments[0].word))

    def cmd_lindex(self, a):
        self.arity(a, 2, 2, 'lindex lista indice')
        return I.Lindex(*self.words(a.arguments))

    def cmd_lappend(self, a):
        self.arity(a, 1, None, 'lappend nombre ?valor ...?')
        name, _ = self.target(a.arguments[0].word, 'El nombre de lappend', allow_index=False)
        return I.Lappend(name, self.words(a.arguments[1:]))

    def cmd_join(self, a):
        self.arity(a, 1, 2, 'join lista ?separador?')
        values = self.words(a.arguments)
        return I.ListJoin(values[0], values[1] if len(values) == 2 else None)

    def cmd_lset(self, a):
        self.arity(a, 3, 3, 'lset nombre indice valor')
        name, _ = self.target(a.arguments[0].word, 'El nombre de lset', allow_index=False)
        index, value = self.words(a.arguments[1:])
        return I.Lset(name, index, value)

    def cmd_split(self, a):
        self.arity(a, 1, 2, 'split texto ?separadores?')
        values = self.words(a.arguments)
        return I.Split(values[0], values[1] if len(values) == 2 else None)

    def cmd_dict(self, a):
        self.arity(a, 1, None, 'dict create|get|exists|set ...')
        sub = _literal_word_text(a.arguments[0].word, 'El subcomando de dict')
        rest = a.arguments[1:]
        if sub == 'create':
            if len(rest) % 2:
                raise CommandError('dict create requiere pares clave valor', a.command.span)
            return I.DictCreate(self.words(rest))
        if sub in ('get', 'exists'):
            if len(rest) != 2:
                raise CommandError(f'Uso: dict {sub} diccionario clave', a.command.span)
            value, key = self.words(rest)
            return I.DictGet(value, key) if sub == 'get' else I.DictExists(value, key)
        if sub == 'set':
            if len(rest) != 3:
                raise CommandError('Uso: dict set nombre clave valor', a.command.span)
            name, _ = self.target(rest[0].word, 'El nombre de dict set', allow_index=False)
            key, value = self.words(rest[1:])
            return I.DictSet(name, key, value)
        raise CommandError(f'Subcomando de dict no soportado: {sub}', a.arguments[0].word.span)

    def cmd_string(self, a):
        self.arity(a, 2, 3, 'string length|toupper|tolower|compare texto ?texto?')
        sub = _literal_word_text(a.arguments[0].word, 'El subcomando de string')
        expected = {'length': 1, 'toupper': 1, 'tolower': 1, 'compare': 2}
        if sub not in expected:
            raise CommandError(f'Subcomando de string no soportado: {sub}', a.arguments[0].word.span)
        if len(a.arguments) - 1 != expected[sub]:
            raise CommandError(f'string {sub} requiere {expected[sub]} argumento(s)', a.command.span)
        return I.StringOp(sub, self.words(a.arguments[1:]))


def traducir(script: M.Script) -> I.Block:
    return Traductor().script(script)
