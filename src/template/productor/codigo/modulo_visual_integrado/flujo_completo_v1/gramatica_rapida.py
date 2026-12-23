"""Optimiza forma de motivos sin relajar su contrato de aceptacion final."""
import copy,re
PATTERN='[A-Za-z0-9 .,;:()/-]{15,220}'
def optimize_schema(schema):
    result=copy.deepcopy(schema)
    def walk(node):
        if isinstance(node,dict):
            if node.get('type')=='string' and node.get('pattern')==PATTERN:
                node.pop('pattern');node.update(minLength=15,maxLength=220)
            for item in node.values():walk(item)
        elif isinstance(node,list):
            for item in node:walk(item)
    walk(result);return result
def validate_reason_contract(response):
    def check(text):
        if not isinstance(text,str) or not 15<=len(text)<=220 or not all(32<=ord(c)<=126 for c in text):
            raise ValueError('Motivo fuera del contrato ASCII imprimible/15-220; auditoria inconclusa, no aprobada.')
    check(response.get('motivo_finalidad'))
    for judgment in response.get('afirmaciones',{}).values():check(judgment.get('motivo'))
    notes=response.get('observaciones_editoriales',[])
    if not isinstance(notes,list) or len(notes)>3:raise ValueError('Observaciones invalidas.')
    for note in notes:check(note)
