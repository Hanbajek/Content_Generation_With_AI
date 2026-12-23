"""Separar hechos del afiche de controles privados del corrector."""
import json


def sparse_messages(data,content,spec,error=''):
    from contexto_institucional import context
    from contexto_siglas import evidence_rows
    from distribucion_editorial import body_facts
    identity=context(data)
    brief=dict(actividad=data.get('tema'),tipo=data.get('tipo_pieza'),
        institucion=identity.get('institucion'),
        redactar=list(spec['edits']),
        textos_existentes={key:content.get(key) for key in spec['locked_fields'] if content.get(key)})
    for key in ('nombre','publico_objetivo','accion_participacion'):
        if data.get(key):brief[key]=data[key]
    details=body_facts(data,('informacion_adicional','informacion_pieza','actividades'))
    if details:brief['informacion']=details
    definitions=[{key:row[key] for key in ('sigla','denominacion')} for row in evidence_rows(data)]
    if definitions:brief['siglas']=definitions
    system='''Eres redactor de afiches universitarios. Escribe el texto final para el publico de la Universidad Nacional de Colombia. No escribas un informe del encargo ni instrucciones para redactarlo.
Devuelve JSON con titulo, subtitulo, descripcion y cta. Conserva los textos existentes y redacta los campos pedidos. El cuerpo comunica la actividad en una frase completa, con voz clara, cercana y sobria. Subtitulo y CTA pueden ser null si no añaden nada al cuerpo. Usa la informacion del encargo sin completar destinatarios, fechas, mecanismos ni condiciones ausentes. El nombre de la institucion no confirma esos datos.'''
    # No forma parte del content que se envía al modelo. El controlador usa
    # estos datos para permisos y decodificación; pueden contener diagnósticos.
    private=dict(development=True,sparse_topic=True,edits={field:{} for field in spec['edits']},
        description_max_chars=spec.get('description_max_chars'),format_error=error or None)
    return [dict(role='system',content=system),dict(role='user',content=json.dumps(brief,ensure_ascii=False),_unal_revision=private)]


def model_messages(messages):
    """Nunca depender de que una plantilla ignore claves privadas extra."""
    return [{key:message[key] for key in ('role','content') if key in message} for message in messages]


def revision_runtime(messages):
    private=messages[-1].get('_unal_revision') or {}
    if private:return dict(private)
    payload=json.loads(messages[-1]['content'])
    return dict(development=bool(payload.get('desarrollo_desde_tema')),
        sparse_topic=bool(payload.get('presupuesto_breve')),edits=payload.get('campos_editables',{}))
