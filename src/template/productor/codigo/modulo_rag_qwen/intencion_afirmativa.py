"""Reconoce menciones afirmativas sin convertir prohibiciones en encargos.

Heuristica sintactica acotada, no clasificador semantico universal.
"""
import re
def mentions(text,pattern):
    for clause in re.split(r'[.!?;\n]|\bpero\b',text):
        for match in re.finditer(pattern,clause):
            before=clause[:match.start()]
            prohibited=re.search(r'\bno\s+(?:anad\w*|agreg\w*|inclu\w*|mencion\w*|anunci\w*|invent\w*|exig\w*|requier\w*|hay|tiene|habra|es|se\s+(?:requiere|exige|solicita))\b[^.!?;]*$',before)
            without=re.search(r'\bsin\s+(?:(?:necesidad|requisito|proceso|tramite)\s+de\s+)?(?:\w+\s+){0,2}$',before)
            neither=re.search(r'\bni\s+(?:\w+\s+){0,1}$',before)
            if not (prohibited or without or neither):return True
    return False
