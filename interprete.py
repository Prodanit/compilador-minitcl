# -*- coding: utf-8 -*-
"""Intérprete tree-walk de MiniTcl.

Base: el taller 70/30 del curso (E1-E6 resueltos por el equipo), copiado del
cuaderno interprete/Taller_Construccion_Interprete_MiniTcl_70_30.ipynb.

Cambios del proyecto (marcados con  # PROYECTO):
  - number() acepta cadenas numéricas ("5" -> 5): en Tcl todo valor es texto.
  - to_text(): las listas se imprimen como en Tcl ("1 2 3"), no como en Python.
  - == y != comparan como texto si algún lado no es numérico.
  - For: break/continue dentro del incremento (contrato de E4).
  - Nodos nuevos: Located (línea del error), listas, dict, split, string,
    incr/append vía Assign, catch, error, unset.
"""
from dataclasses import dataclass, field
from multimethod import multimeta
import operator
import math
import re

class MiniTclError(Exception):
    # PROYECTO: 'span' lo llena el nodo Located con la posición del comando que falló.
    span = None

class BudgetError(MiniTclError):  # PROYECTO: catch no debe ocultar un ciclo infinito
    pass

class PendingFeature(NotImplementedError):
    pass

class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class BreakSignal(Exception):
    pass

class ContinueSignal(Exception):
    pass

@dataclass
class Literal:
    value: object

@dataclass
class Var:
    name: str

@dataclass
class Binary:
    op: str
    left: object
    right: object

@dataclass
class Unary:
    op: str
    operand: object

@dataclass
class MathCall:
    name: str
    argument: object

@dataclass
class Join:
    parts: list

@dataclass
class ListExpr:
    items: list

@dataclass
class Block:
    statements: list

@dataclass
class Assign:
    name: str
    value: object

@dataclass
class ArrayGet:
    name: str
    index: object

@dataclass
class ArraySet:
    name: str
    index: object
    value: object

@dataclass
class Print:
    value: object

@dataclass
class If:
    condition: object
    then_body: Block
    else_body: Block = field(default_factory=lambda: Block([]))

@dataclass
class While:
    condition: object
    body: Block

@dataclass
class For:
    init: Block
    condition: object
    update: Block
    body: Block

@dataclass
class Foreach:
    name: str
    iterable: object
    body: Block

@dataclass
class Proc:
    name: str
    parameters: list[str]
    body: Block

@dataclass
class Call:
    name: str
    arguments: list

@dataclass
class Return:
    value: object = field(default_factory=lambda: Literal(''))

@dataclass
class Break:
    pass

@dataclass
class Continue:
    pass

# ---------------------------------------------------------------- PROYECTO
# Nodos nuevos que necesita el traductor para cubrir el perfil del curso.

@dataclass
class Located:          # envuelve un comando y recuerda su posición en la fuente
    node: object
    span: object

@dataclass
class StrCompare:       # eq / ne de expr: comparación de texto
    op: str
    left: object
    right: object

@dataclass
class ToList:           # foreach sobre texto: "1 2 3" se interpreta como lista
    value: object

@dataclass
class Llength:
    value: object

@dataclass
class Lindex:
    value: object
    index: object

@dataclass
class Lappend:
    name: str
    items: list

@dataclass
class ListJoin:
    value: object
    separator: object = None

@dataclass
class Lset:
    name: str
    index: object
    value: object

@dataclass
class Split:
    value: object
    separators: object = None

@dataclass
class DictCreate:
    items: list

@dataclass
class DictGet:
    value: object
    key: object

@dataclass
class DictExists:
    value: object
    key: object

@dataclass
class DictSet:
    name: str
    key: object
    value: object

@dataclass
class StringOp:
    op: str
    arguments: list

@dataclass
class Catch:
    body: Block
    var: object = None

@dataclass
class Raise:
    message: object

@dataclass
class Unset:
    name: str

class Environment:
    def __init__(self):
        self.frames = [{}]

    @property
    def current(self):
        return self.frames[-1]

    def get(self, name):
        if name not in self.current:
            raise MiniTclError(f'Variable inexistente: {name}')
        value = self.current[name]
        if isinstance(value, dict):
            raise MiniTclError(f'{name} es un arreglo')
        return value

    def set(self, name, value):
        if isinstance(self.current.get(name), dict):
            raise MiniTclError(f'{name} es un arreglo')
        self.current[name] = value
        return value

_INT = re.compile(r'[+-]?\d+')
_FLOAT = re.compile(r'[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?')

def number(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):                      # PROYECTO
        text = value.strip()
        if _INT.fullmatch(text):
            return int(text)
        if _FLOAT.fullmatch(text):
            return float(text)
    raise MiniTclError(f'Se esperaba un número: {to_text(value)!r}')

def is_number(value):
    try:
        number(value)
        return True
    except MiniTclError:
        return False

def to_text(value):                                  # PROYECTO
    """Representación textual Tcl: las listas se separan con espacios."""
    if isinstance(value, list):
        out = []
        for item in value:
            t = to_text(item)
            out.append('{' + t + '}' if t == '' or re.search(r'\s', t) else t)
        return ' '.join(out)
    return str(value)

def to_list(value):                                  # PROYECTO
    """Interpreta un valor como lista Tcl: respeta los grupos {a b}."""
    if isinstance(value, list):
        return list(value)
    if isinstance(value, (int, float)):
        return [value]
    text, items, i = str(value), [], 0
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        if text[i] == '{':
            depth, j = 1, i + 1
            while j < len(text) and depth:
                depth += {'{': 1, '}': -1}.get(text[j], 0)
                j += 1
            if depth:
                raise MiniTclError(f'Lista mal formada: {text!r}')
            items.append(text[i + 1:j - 1])
            i = j
        else:
            j = i
            while j < len(text) and not text[j].isspace():
                j += 1
            items.append(text[i:j])
            i = j
    return items

def truth(value):
    return number(value) != 0

class Interpreter(metaclass=multimeta):
    def __init__(self, max_steps=10000, max_depth=80):
        self.env = Environment()
        self.procedures = {}
        self.output = []
        self.steps = 0
        self.max_steps = max_steps
        self.max_depth = max_depth
        self.on_output = None

    def tick(self):
        self.steps += 1
        if self.steps > self.max_steps:
            raise BudgetError('Presupuesto de pasos agotado (¿ciclo infinito?)')

    def visit(self, nodo: Literal):
        self.tick()
        return nodo.value

    def visit(self, nodo: Var):
        self.tick()
        return self.env.get(nodo.name)

    def visit(self, nodo: Block):
        self.tick()
        result = ''
        for statement in nodo.statements:
            result = self.visit(statement)
        return result

    def visit(self, nodo: Assign):
        self.tick()
        return self.env.set(nodo.name, self.visit(nodo.value))

    def visit(self, nodo: Join):
        self.tick()
        return ''.join(to_text(self.visit(part)) for part in nodo.parts)

    def visit(self, nodo: ListExpr):
        self.tick()
        return [self.visit(item) for item in nodo.items]

    def visit(self, nodo: Print):
        self.tick()
        text = to_text(self.visit(nodo.value))
        self.output.append(text)
        if self.on_output:                 # PROYECTO: la CLI imprime en vivo
            self.on_output(text)
        return ''

    def visit(self, nodo: Unary):
        self.tick()
        value = number(self.visit(nodo.operand))
        if nodo.op == '+': return +value
        if nodo.op == '-': return -value
        if nodo.op == '!': return int(not truth(value))
        raise MiniTclError(f'Operador unario desconocido: {nodo.op}')

    def visit(self, nodo: Binary):
        self.tick()
        if nodo.op in ('&&', '||'):
            return self.logic(nodo)  # E1
        operations = {'+': operator.add, '-': operator.sub, '*': operator.mul,
                      '/': operator.truediv, '%': operator.mod, '**': operator.pow,
                      '<': operator.lt, '<=': operator.le, '>': operator.gt,
                      '>=': operator.ge, '==': operator.eq, '!=': operator.ne}
        if nodo.op not in operations:
            raise MiniTclError(f'Operador desconocido: {nodo.op}')
        left = self.visit(nodo.left)
        right = self.visit(nodo.right)
        # PROYECTO: en Tcl, == y != sobre texto no numérico comparan cadenas.
        if nodo.op in ('==', '!=') and not (is_number(left) and is_number(right)):
            equal = to_text(left) == to_text(right)
            return int(equal if nodo.op == '==' else not equal)
        left, right = number(left), number(right)
        try:
            result = operations[nodo.op](left, right)
            if isinstance(result, complex):
                raise MiniTclError('Resultado complejo no admitido')
            return int(result) if isinstance(result, bool) else result
        except ZeroDivisionError:
            raise MiniTclError('División por cero') from None
        except (ArithmeticError, ValueError) as error:
            raise MiniTclError(str(error)) from None

    def logic(self, nodo: Binary):
        left = truth(self.visit(nodo.left))
        if nodo.op == '&&':
            return int(truth(self.visit(nodo.right))) if left else 0
        if nodo.op == '||':
            return 1 if left else int(truth(self.visit(nodo.right)))
        raise MiniTclError(f'Operador lógico desconocido: {nodo.op}')

    def visit(self, nodo: MathCall):
        self.tick()
        functions = {'abs': abs, 'sqrt': math.sqrt, 'sin': math.sin, 'cos': math.cos}
        if nodo.name not in functions:
            raise MiniTclError(f'Función desconocida: {nodo.name}')
        value = number(self.visit(nodo.argument))
        try:
            return functions[nodo.name](value)
        except (ArithmeticError, ValueError) as error:
            raise MiniTclError(str(error)) from None

    def visit(self, nodo: If):
        self.tick()
        branch = nodo.then_body if truth(self.visit(nodo.condition)) else nodo.else_body
        self.visit(branch)
        return ''

    def visit(self, nodo: Proc):
        self.tick()
        if len(set(nodo.parameters)) != len(nodo.parameters):
            raise MiniTclError('Parámetros repetidos')
        self.procedures[nodo.name] = nodo
        return ''

    def visit(self, nodo: Return):
        self.tick()
        raise ReturnSignal(self.visit(nodo.value))

    def visit(self, nodo: Break):
        self.tick()
        raise BreakSignal()

    def visit(self, nodo: Continue):
        self.tick()
        raise ContinueSignal()

    def visit(self, nodo: ArrayGet):
        self.tick()
        index = str(self.visit(nodo.index))
        if nodo.name not in self.env.current:
            raise MiniTclError(f'Arreglo inexistente: {nodo.name}')
        arr = self.env.current[nodo.name]
        if not isinstance(arr, dict):
            raise MiniTclError(f'{nodo.name} no es un arreglo')
        if index not in arr:
            raise MiniTclError(f'Clave inexistente: {index}')
        return arr[index]

    def visit(self, nodo: ArraySet):
        self.tick()
        index = str(self.visit(nodo.index))
        value = self.visit(nodo.value)

        if nodo.name in self.env.current and not isinstance(self.env.current[nodo.name], dict):
            raise MiniTclError(f'{nodo.name} ya es un escalar')

        if nodo.name not in self.env.current:
            self.env.current[nodo.name] = {}

        self.env.current[nodo.name][index] = value
        return value

    def visit(self, nodo: While):
        self.tick()
        while truth(self.visit(nodo.condition)):
            self.tick()
            try:
                self.visit(nodo.body)
            except ContinueSignal:
                continue
            except BreakSignal:
                break
        return ''

    def visit(self, nodo: For):
        self.tick()
        self.visit(nodo.init)
        while truth(self.visit(nodo.condition)):
            self.tick()
            try:
                self.visit(nodo.body)
            except ContinueSignal:
                pass
            except BreakSignal:
                break
            # PROYECTO (contrato E4): break en el incremento termina el ciclo;
            # continue en el incremento vuelve a evaluar la condición.
            try:
                self.visit(nodo.update)
            except ContinueSignal:
                pass
            except BreakSignal:
                break
        return ''

    def visit(self, nodo: Foreach):
        self.tick()
        iterable = self.visit(nodo.iterable)
        if not isinstance(iterable, list):
            raise MiniTclError('Foreach requiere una lista')

        for item in list(iterable):
            self.tick()
            self.env.set(nodo.name, item)
            try:
                self.visit(nodo.body)
            except ContinueSignal:
                continue
            except BreakSignal:
                break
        return ''

    def visit(self, nodo: Call):
        self.tick()
        if nodo.name not in self.procedures:
            raise MiniTclError(f'Procedimiento no definido: {nodo.name}')

        proc = self.procedures[nodo.name]
        if len(nodo.arguments) != len(proc.parameters):
            raise MiniTclError(f'Aridad incorrecta en {nodo.name}')

        if len(self.env.frames) - 1 >= self.max_depth:
            raise MiniTclError('Profundidad máxima excedida')

        args = [self.visit(arg) for arg in nodo.arguments]

        new_frame = dict(zip(proc.parameters, args))
        self.env.frames.append(new_frame)

        try:
            try:
                result = self.visit(proc.body)
            except ReturnSignal as signal:
                result = signal.value
        except (BreakSignal, ContinueSignal) as signal:
            raise _located('break/continue escapó de un procedimiento', signal)
        finally:
            self.env.frames.pop()

        return result

    # ------------------------------------------------------------ PROYECTO
    # Las sobrecargas nuevas van en la MISMA clase para que multimeta las
    # registre junto a las del taller.

    def visit(self, nodo: Located):
        # No consume pasos: solo anota en el error (o en la señal) qué comando falló.
        try:
            return self.visit(nodo.node)
        except (MiniTclError, ReturnSignal, BreakSignal, ContinueSignal) as error:
            if getattr(error, 'span', None) is None:
                error.span = nodo.span
            raise

    def visit(self, nodo: StrCompare):
        self.tick()
        equal = to_text(self.visit(nodo.left)) == to_text(self.visit(nodo.right))
        return int(equal if nodo.op == 'eq' else not equal)

    def visit(self, nodo: ToList):
        self.tick()
        return to_list(self.visit(nodo.value))

    def visit(self, nodo: Llength):
        self.tick()
        return len(to_list(self.visit(nodo.value)))

    def visit(self, nodo: Lindex):
        self.tick()
        items = to_list(self.visit(nodo.value))
        index = number(self.visit(nodo.index))
        if not isinstance(index, int):
            raise MiniTclError(f'Índice de lista no entero: {index}')
        return items[index] if 0 <= index < len(items) else ''

    def visit(self, nodo: Lappend):
        self.tick()
        current = self.env.current.get(nodo.name, [])
        items = to_list(current) if not isinstance(current, dict) else None
        if items is None:
            raise MiniTclError(f'{nodo.name} es un arreglo')
        items.extend(self.visit(item) for item in nodo.items)
        return self.env.set(nodo.name, items)

    def visit(self, nodo: ListJoin):
        self.tick()
        items = to_list(self.visit(nodo.value))
        sep = ' ' if nodo.separator is None else to_text(self.visit(nodo.separator))
        return sep.join(to_text(item) for item in items)

    def visit(self, nodo: Lset):
        self.tick()
        if nodo.name not in self.env.current:
            raise MiniTclError(f'Variable inexistente: {nodo.name}')
        current = self.env.current[nodo.name]
        if isinstance(current, dict):
            raise MiniTclError(f'{nodo.name} es un arreglo')
        items = to_list(current)
        index = number(self.visit(nodo.index))
        if not isinstance(index, int) or not 0 <= index < len(items):
            raise MiniTclError(f'Índice de lista fuera de rango: {index}')
        items = list(items)
        items[index] = self.visit(nodo.value)
        return self.env.set(nodo.name, items)

    def visit(self, nodo: Split):
        self.tick()
        text = to_text(self.visit(nodo.value))
        seps = ' \t\n' if nodo.separators is None else to_text(self.visit(nodo.separators))
        if seps == '':
            return list(text)
        return re.split('[' + re.escape(seps) + ']', text)

    # Los diccionarios se guardan como lista plana de pares [k1, v1, k2, v2...],
    # igual que su representación textual en Tcl.
    def _pairs(self, value):
        items = to_list(value)
        if len(items) % 2:
            raise MiniTclError('Diccionario con número impar de elementos')
        return [(items[i], items[i + 1]) for i in range(0, len(items), 2)]

    def _dict_put(self, pairs, key, value):
        for i, (k, _) in enumerate(pairs):
            if to_text(k) == to_text(key):
                pairs[i] = (k, value)
                return pairs
        pairs.append((key, value))
        return pairs

    def _flatten(self, pairs):
        return [x for pair in pairs for x in pair]

    def visit(self, nodo: DictCreate):
        self.tick()
        values = [self.visit(item) for item in nodo.items]
        if len(values) % 2:
            raise MiniTclError('dict create requiere pares clave valor')
        pairs = []
        for i in range(0, len(values), 2):
            self._dict_put(pairs, values[i], values[i + 1])
        return self._flatten(pairs)

    def visit(self, nodo: DictGet):
        self.tick()
        key = to_text(self.visit(nodo.key))
        for k, v in self._pairs(self.visit(nodo.value)):
            if to_text(k) == key:
                return v
        raise MiniTclError(f'Clave no encontrada en el diccionario: {key}')

    def visit(self, nodo: DictExists):
        self.tick()
        key = to_text(self.visit(nodo.key))
        return int(any(to_text(k) == key for k, _ in self._pairs(self.visit(nodo.value))))

    def visit(self, nodo: DictSet):
        self.tick()
        key = self.visit(nodo.key)
        value = self.visit(nodo.value)
        current = self.env.current.get(nodo.name, [])
        pairs = self._dict_put(self._pairs(current), key, value)
        return self.env.set(nodo.name, self._flatten(pairs))

    def visit(self, nodo: StringOp):
        self.tick()
        args = [to_text(self.visit(a)) for a in nodo.arguments]
        if nodo.op == 'length':  return len(args[0])
        if nodo.op == 'toupper': return args[0].upper()
        if nodo.op == 'tolower': return args[0].lower()
        if nodo.op == 'compare': return (args[0] > args[1]) - (args[0] < args[1])
        raise MiniTclError(f'Subcomando de string desconocido: {nodo.op}')

    def visit(self, nodo: Catch):
        # catch {cuerpo} ?var?  -> 0 si terminó bien, 1 si hubo error.
        self.tick()
        try:
            result, code = self.visit(nodo.body), 0
        except BudgetError:
            raise
        except MiniTclError as error:
            result, code = str(error), 1
        if nodo.var is not None:
            self.env.set(nodo.var, result)
        return code

    def visit(self, nodo: Raise):
        self.tick()
        raise MiniTclError(to_text(self.visit(nodo.message)))

    def visit(self, nodo: Unset):
        self.tick()
        if nodo.name not in self.env.current:
            raise MiniTclError(f'No se puede borrar {nodo.name}: no existe')
        del self.env.current[nodo.name]
        return ''

@dataclass
class RunResult:
    value: object
    output: list[str]

class MiniTcl:
    def __init__(self, max_steps=10000, max_depth=80):
        self.interpreter = Interpreter(max_steps, max_depth)

    def run(self, program: Block):
        engine = self.interpreter
        engine.output.clear()
        engine.steps = 0
        try:
            value = engine.visit(program)
        except ReturnSignal as signal:
            raise _located('return fuera de procedimiento', signal) from None
        except BreakSignal as signal:
            raise _located('break fuera de ciclo', signal) from None
        except ContinueSignal as signal:
            raise _located('continue fuera de ciclo', signal) from None
        return RunResult(value, engine.output.copy())


def _located(message, signal):
    """PROYECTO: el error conserva la posición que Located anotó en la señal."""
    error = MiniTclError(message)
    error.span = getattr(signal, 'span', None)
    return error
