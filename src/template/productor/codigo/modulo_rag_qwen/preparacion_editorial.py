"""Dependencia opcional: omitir si falta, sin inventarla ni pedirla."""
import copy
def prepare(data):
    result=copy.deepcopy(data)
    if not result.get('dependencia') or (isinstance(result['dependencia'],str) and not result['dependencia'].strip()):
        result.pop('dependencia',None)
    internal={key:result.pop(key) for key in ('pendientes_internos','notas_preparacion') if key in result}
    return dict(status='ready',data=result,internal=internal,dependency_policy='optional_omit_when_absent')
