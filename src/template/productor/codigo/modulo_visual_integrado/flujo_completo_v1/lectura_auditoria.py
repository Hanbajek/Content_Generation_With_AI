"""Lee el objeto exterior; no confunde una evaluacion interna con una auditoria.

Solo puede recuperar comentarios editoriales opcionales mal formados al final.
Los campos que determinan fidelidad deben ser JSON valido y quedan intactos.
"""
import json
import re
from auditoria_editorial import FIELDS,COPY_FIELDS,canonical

def normalize_response(value):
    # El esquema de generación usa claves únicas para impedir que una lista
    # repita el título y deje sin revisar el cuerpo. Normalizar sin cambiar
    # juicios ni evidencias permite conservar el verificador de listas.
    if isinstance(value.get('evaluaciones'),dict):
        value={**value,'evaluaciones':[dict(item,campo=field) if isinstance(item,dict) else item
                                      for field,item in value['evaluaciones'].items()]}
    if isinstance(value.get('cobertura_datos'),dict):
        value={**value,'cobertura_datos':[dict(item,id=key) if isinstance(item,dict) else item
                                        for key,item in value['cobertura_datos'].items()]}
    # El modelo a veces comprueba datos fuente ademas de la salida. Conservar
    # esas notas, sin sustituir con ellas la comprobacion de campos generados.
    if not isinstance(value.get('evaluaciones'),list): return value
    kept=[]; extra=[]
    for item in value['evaluaciones']:
        if isinstance(item,dict) and isinstance(item.get('campo'),str):
            field=canonical(item['campo'])
            if field in FIELDS and field not in COPY_FIELDS:
                extra.append(item); continue
            if field in COPY_FIELDS: item={**item,'campo':field}
        kept.append(item)
    if extra:
        value={**value,'evaluaciones':kept,'_format_recovery':{**value.get('_format_recovery',{}),
               'additional_source_checks':extra,'factual_fields_changed':False}}
    else: value={**value,'evaluaciones':kept}
    return value

def parse_audit_response(raw):
    clean=re.sub(r'<think>.*?</think>','',raw,flags=re.S)
    start=clean.find('{')
    if start<0: raise ValueError('La auditoria no contiene un objeto JSON exterior.')
    source=clean[start:]
    try:
        value,_=json.JSONDecoder().raw_decode(source)
        if not isinstance(value,dict): raise ValueError('La auditoria debe ser un objeto.')
        return normalize_response(value)
    except json.JSONDecodeError as original:
        # json.loads garantiza que todos los objetos/listas previos cierran:
        # un corte dentro de una evaluacion o cadena no puede recuperarse aqui.
        for match in re.finditer(r',\s*"observaciones_editoriales"\s*:',source):
            try: prefix=json.loads(source[:match.start()]+'}')
            except json.JSONDecodeError: continue
            if not isinstance(prefix,dict) or not {'evaluaciones','finalidad_conservada','motivo_finalidad'}<=prefix.keys():
                continue
            prefix['observaciones_editoriales']=['Observaciones editoriales conservadas en texto crudo por formato JSON invalido; revision editorial pendiente.']
            prefix['_format_recovery']=dict(scope='solo observaciones editoriales opcionales',
                                             raw_tail=source[match.end():],error=str(original),
                                             factual_fields_changed=False)
            return normalize_response(prefix)
        raise ValueError('JSON exterior de auditoria invalido en campos factuales; no se recupera desde objetos internos.') from original
