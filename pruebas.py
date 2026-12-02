# -*- coding: utf-8 -*-
"""Corre las tres baterías de pruebas:  python pruebas.py"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    ('Frontend: lexer + parser + análisis de comandos', 'pruebas_frontend.py', 'RESULTADO'),
    ('Intérprete: taller 70/30 (E1-E6)', 'pruebas_interprete.py', None),
    ('Compilador completo: fuente -> salida / errores', 'pruebas_compilador.py', 'RESULTADO'),
]

failed = 0
for title, script, marker in SUITES:
    # En Windows la salida de un proceso hijo usa la codificación del sistema (cp1252),
    # no UTF-8: se fuerza UTF-8 para que las tildes no rompan la lectura.
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    result = subprocess.run([sys.executable, script], cwd=HERE, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', env=env)
    lines = (result.stdout or '').strip().splitlines()
    summary = next((l for l in lines if marker and l.startswith(marker)), None)
    if summary is None and lines:
        summary = ' | '.join(l for l in lines if l.startswith('{') or l.startswith('Pruebas propias'))
    status = 'OK   ' if result.returncode == 0 else 'FALLA'
    failed += result.returncode != 0
    print(f'{status} {title}\n      {summary}')
    if result.returncode != 0:
        print((result.stdout or '')[-1500:], (result.stderr or '')[-1500:])

print('\nTodo en orden.' if not failed else f'\n{failed} batería(s) con fallas.')
sys.exit(1 if failed else 0)
