# -*- coding: utf-8 -*-
"""Pruebas del taller 70/30 (31 suministradas + 4 de integración + 6 propias),
corridas contra el intérprete del proyecto para comprobar que no se rompió nada."""
from interprete import *

@dataclass
class Case:
    name: str
    program: Block
    expected: object = None
    output: object = None
    error: object = None
    feature: object = None

L = Literal  # Abreviaturas únicamente para escribir pruebas.
V = Var
B = Binary
S = Assign
K = lambda *items: Block(list(items))
inc = lambda name: S(name, B('+', V(name), L(1)))

cases = [
    Case('expresión', K(B('+', L(2), B('*', L(3), L(4)))), 14),
    Case('asignación', K(S('x', L(4)), V('x')), 4),
    Case('unario', K(Unary('!', L(0))), 1),
    Case('función', K(MathCall('sqrt', L(81))), 9.0),
    Case('rama diferida', K(If(L(0), K(V('ausente')))), ''),
    Case('interpolación', K(Print(Join([L('x='), L(4)]))), '', ['x=4']),
    Case('variable ausente', K(V('x')), error=MiniTclError),
    Case('división cero', K(B('/', L(1), L(0))), error=MiniTclError),
    Case('return superior', K(Return(L(1))), error=MiniTclError),
    Case('break superior', K(Break()), error=MiniTclError),
    Case('continue superior', K(Continue()), error=MiniTclError),
    Case('E1 AND omite', K(B('&&', L(0), V('ausente'))), 0, feature='E1'),
    Case('E1 OR omite', K(B('||', L(1), B('/', L(1), L(0)))), 1, feature='E1'),
    Case('E1 normaliza', K(B('&&', L(3), L(7))), 1, feature='E1'),
    Case('E1 RHS necesario', K(B('||', L(0), V('ausente'))), error=MiniTclError, feature='E1'),
    Case('E2 escribir leer', K(ArraySet('a', L(2), L(9)), ArrayGet('a', L(2))), 9, feature='E2'),
    Case('E2 clave ausente', K(ArraySet('a', L(2), L(9)), ArrayGet('a', L(3))), error=MiniTclError, feature='E2'),
    Case('E2 escalar', K(S('a', L(2)), ArraySet('a', L(0), L(1))), error=MiniTclError, feature='E2'),
    Case('E2 no sobrescribir', K(ArraySet('a', L(0), L(1)), S('a', L(3))), error=MiniTclError, feature='E2'),
    Case('E3 reevaluar', K(S('i', L(0)), While(B('<', V('i'), L(3)), K(inc('i'))), V('i')), 3, feature='E3'),
    Case('E3 cero vueltas', K(While(L(0), K(V('ausente')))), '', feature='E3'),
    Case('E3 break', K(While(L(1), K(Break()))), '', feature='E3'),
    Case('E4 continue incrementa', K(For(K(S('i', L(0))), B('<', V('i'), L(3)), K(inc('i')), K(Continue())), V('i')), 3, feature='E4'),
    Case('E4 break omite incremento', K(For(K(S('i', L(0))), L(1), K(inc('i')), K(Break())), V('i')), 0, feature='E4'),
    Case('E5 suma', K(S('s', L(0)), Foreach('x', ListExpr([L(1), L(2), L(3)]), K(S('s', B('+', V('s'), V('x'))))), V('s')), 6, feature='E5'),
    Case('E5 vacío conserva', K(S('x', L(9)), Foreach('x', ListExpr([]), K(V('ausente'))), V('x')), 9, feature='E5'),
    Case('E5 exige lista', K(Foreach('x', L(3), K())), error=MiniTclError, feature='E5'),
    Case('E6 llamada', K(Proc('doble', ['x'], K(Return(B('*', V('x'), L(2))))), Call('doble', [L(8)])), 16, feature='E6'),
    Case('E6 aislamiento', K(S('x', L(9)), Proc('p', ['x'], K(inc('x'))), Call('p', [L(2)]), V('x')), 9, feature='E6'),
    Case('E6 aridad', K(Proc('p', ['x'], K()), Call('p', [])), error=MiniTclError, feature='E6'),
    Case('E6 break frontera', K(Proc('p', [], K(Break())), Call('p', [])), error=MiniTclError, feature='E6'),
]

def check(case):
    try:
        result = MiniTcl(max_steps=1000).run(case.program)
    except PendingFeature:
        raise
    except MiniTclError:
        if case.error == MiniTclError: return
        raise
    if case.error:
        raise AssertionError('Faltó el error esperado')
    assert result.value == case.expected, (result.value, case.expected)
    if case.output is not None:
        assert result.output == case.output, (result.output, case.output)

REQUIRE_COMPLETE = True
counts = {'OK': 0, 'PENDIENTE': 0, 'FALLO': 0}
for case in cases:
    try:
        check(case)
        status = 'OK'
    except PendingFeature as error:
        status = 'PENDIENTE' if str(error) == case.feature else 'FALLO'
    except Exception as error:
        status = 'FALLO'
        print(type(error).__name__, str(error))
    counts[status] += 1
    print(status, case.name)
print(counts)
assert counts['FALLO'] == 0
if REQUIRE_COMPLETE:
    assert counts['PENDIENTE'] == 0

factorial = Proc('fact', ['n'], K(
    If(B('<=', V('n'), L(1)), K(Return(L(1)))),
    Return(B('*', V('n'), Call('fact', [B('-', V('n'), L(1))])))
))

def recursion_test():
    assert MiniTcl().run(K(factorial, Call('fact', [L(5)]))).value == 120

def restore_test():
    app = MiniTcl()
    app.run(K(S('x', L(9)), Proc('falla', ['x'], K(V('ausente')))))
    try:
        app.run(K(Call('falla', [L(2)])))
    except MiniTclError:
        pass
    else:
        raise AssertionError('Se esperaba un error')
    assert len(app.interpreter.env.frames) == 1
    assert app.run(K(V('x'))).value == 9

def return_test():
    program = K(Proc('p', [], K(While(L(1), K(Return(L(7)))))), Call('p', []))
    assert MiniTcl().run(program).value == 7

def limit_test():
    try:
        MiniTcl(max_steps=20).run(K(While(L(1), K())))
    except MiniTclError:
        return
    raise AssertionError('El ciclo vacío no respetó el presupuesto')

integration_counts = {'OK': 0, 'PENDIENTE': 0, 'FALLO': 0}
for test in [recursion_test, restore_test, return_test, limit_test]:
    try:
        test()
        status = 'OK'
    except PendingFeature:
        status = 'PENDIENTE'
    except Exception as error:
        status = 'FALLO'
        print(type(error).__name__, str(error))
    integration_counts[status] += 1
    print(status, test.__name__)
assert integration_counts['FALLO'] == 0
if REQUIRE_COMPLETE:
    assert integration_counts['PENDIENTE'] == 0

student_cases = [
    # E1
    Case('E1 propia: la rama omitida no produce efectos',
         K(S('n', L(0)), B('&&', L(0), S('n', L(1))), V('n')), 0, feature='E1'),

    # E2
    Case('E2 propia: guardar y leer arreglo',
         K(ArraySet('a', L(1), L(5)), ArrayGet('a', L(1))), 5, feature='E2'),

    # E3
    Case('E3 propia: ciclo While simple',
         K(S('i', L(0)), While(B('<', V('i'), L(2)), K(inc('i'))), V('i')), 2, feature='E3'),

    # E4
    Case('E4 propia: ciclo For simple',
         K(For(K(S('i', L(0))), B('<', V('i'), L(2)), K(inc('i')), K()), V('i')), 2, feature='E4'),

    # E5
    Case('E5 propia: iterar lista vacía',
         K(Foreach('x', ListExpr([]), K(Print(V('x'))))), '', [], feature='E5'),

    # E6
    Case('E6 propia: función identidad',
         K(Proc('ident', ['a'], K(Return(V('a')))), Call('ident', [L(9)])), 9, feature='E6'),
]

for case in student_cases:
    check(case)
print('Pruebas propias:', len(student_cases), '(mínimo: 6)')
