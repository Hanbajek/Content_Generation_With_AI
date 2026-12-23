"""Agrupar un pedido confirmado sin completar hechos ni imponer un layout."""
import copy
import json
import re

FLAG='pedido_ordenado_v1'
GUIDANCE='''El pedido está separado por función. intencion_comunicativa describe qué comunicar y a quién; no es una frase para imprimir. datos_confirmados contiene contenido y datos disponibles. orientacion_editorial contiene instrucciones para redactar: aplícalas, no las describas al lector. referencias_estilo solo orienta la voz; reglas_institucionales conserva su autoridad. antecedentes_elegidos solo puede aportar hechos pasados cuando esté activado. salida_solicitada conserva el contrato de campos.
Redacta directamente para el lector. No publiques expresiones del encargo como mensaje pedagógico, quiero una pieza, el objetivo es o este material cuando solo describen la tarea. Conserva el asunto y todos los detalles sustantivos, incluidas negaciones y restricciones. No completes datos pendientes. El orden de este pedido no fija el orden ni las posiciones del flyer. No fuerces CTA ni subtítulo; conserva los que aportan información distinta.'''


def enabled(data):
    return data.get(FLAG) is True


def split_detail(value):
    """Separar solo prefijos explícitos; no reescribir ni inferir el resto."""
    if not isinstance(value,str):return value,None
    patterns=(
        r'^(?P<prefix>(?:un |una )?(?:mensaje|pieza|nota) (?:pedag[oó]gic[oa]|informativ[oa]|institucional) (?:sobre|acerca de)\s+)(?P<content>.+)$',
        r'^(?P<prefix>(?:un |una )?(?:mensaje|pieza|nota) de\s+)(?P<content>(?:gratitud|agradecimiento|reconocimiento)\b.+)$',
    )
    for pattern in patterns:
        match=re.fullmatch(pattern,value,flags=re.I|re.S)
        if match:return match['content'],dict(prefijo=match['prefix'],original=value,
            uso='Instrucción editorial; no copiar como cuerpo.',transformacion='Solo quitar prefijo explícito del contenido para el lector.')
    return value,None


def organize(data,source):
    source=copy.deepcopy(source)
    nested=source.pop('datos_confirmados',None)
    if isinstance(nested,dict):
        if any(key in source and source[key]!=value for key,value in nested.items()):
            raise ValueError('Hay campos confirmados en conflicto; revisar el contrato antes de agrupar.')
        source={**nested,**source}
    elif nested is not None:
        source['datos_confirmados']=nested
    intent={};facts={};editorial={};references={};rules={};history={};output={}
    for key,value in source.items():
        if key in ('tipo_pieza','tema','objetivo','publico_objetivo','contexto_editorial'):
            intent[key]=value
        elif key in ('referencias_estilo',):references[key]=value
        elif key in ('reglas_institucionales','reglas_adicionales'):rules[key]=value
        elif key=='contenido_referencia':
            values=value if isinstance(value,list) else [value]
            marker='ANTECEDENTE HISTORICO (no confirma condiciones actuales). Fuente:'
            historical=[v for v in values if isinstance(v,str) and v.startswith(marker)]
            current=[v for v in values if not (isinstance(v,str) and v.startswith(marker))]
            if current:facts[key]=current
            if historical or not current:history[key]=historical
        elif key=='uso_datos_historicos':history[key]=value
        elif key in ('contrato_salida','contrato_presentacion','criterio_titulo','criterio_cta'):output[key]=value
        elif key in ('solicitud_original','tarea','alcance','orientacion_editorial','correcciones_validador') or key.startswith(('instruccion_','criterio_')):
            editorial[key]=value
        else:facts[key]=value
    instructions=[]
    if 'informacion_pieza' in facts:
        facts['informacion_pieza'],note=split_detail(facts['informacion_pieza'])
        if note:instructions.append(dict(campo='informacion_pieza',**note))
    # El checklist se conserva, con la misma transformación del mismo campo.
    for item in facts.get('datos_a_conservar_en_el_texto',[]):
        if item.get('id')=='informacion_pieza':
            item['detalle'],_=split_detail(item.get('detalle'))
    # v2 también conserva contenido en esta orientación: evitar duplicar la
    # metainstrucción como un hecho en ese segundo lugar.
    if isinstance(editorial.get('orientacion_editorial'),dict):
        value=editorial['orientacion_editorial'].get('contenido_confirmado')
        editorial['orientacion_editorial']['contenido_confirmado'],_=split_detail(value)
    if instructions:editorial['instrucciones_separadas']=instructions
    return dict(intencion_comunicativa=intent,datos_confirmados=facts,
        orientacion_editorial=editorial,referencias_estilo=references,
        reglas_institucionales=rules,antecedentes_elegidos=history,salida_solicitada=output)


def ordered_messages(data,messages):
    if not enabled(data):return messages
    result=copy.deepcopy(messages)
    source=json.loads(result[-1]['content'])
    result[-1]['content']=json.dumps(organize(data,source),ensure_ascii=False)
    result[0]['content']+='\n'+GUIDANCE
    return result


def reconstruction(data,retrieved=(),rules=''):
    from contrato_editorial import make_messages
    original=copy.deepcopy(data);original.pop(FLAG,None)
    messages=make_messages(original,retrieved,rules)
    return ordered_messages(data,messages)


def local_revision(data,messages,retrieved=(),rules=''):
    result=copy.deepcopy(messages)
    payload=json.loads(result[-1]['content'])
    payload['pedido_por_funcion']=json.loads(reconstruction(data,retrieved,rules)[-1]['content'])
    result[-1]['content']=json.dumps(payload,ensure_ascii=False)
    result[0]['content']+='\n'+GUIDANCE+'\nEn esta revisión respeta los campos editables y bloqueados del contrato original; el pedido agrupado no amplía esos permisos.'
    return result
