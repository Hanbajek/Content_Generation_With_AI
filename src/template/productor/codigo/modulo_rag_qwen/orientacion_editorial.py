"""Orientación experimental: conserva función y estilo, separando autoridad."""

FLAG = 'orientacion_editorial_v2'


def reader_message_issues(data,content):
    """Señales acotadas de instrucciones impresas; no califica creatividad."""
    from instrucciones_editoriales import output_leaks
    leaks=output_leaks(data,content)
    if leaks:return leaks
    from desarrollo_no_redundante import enabled as local_development_enabled
    if not (enabled(data) or data.get('pedido_ordenado_v1') is True or local_development_enabled(data)):return []
    import re
    from cobertura_contenido import normalized
    body=normalized(content.get('descripcion') or '').rstrip(' .!')
    purpose=normalized(data.get('objetivo') or '').rstrip(' .!')
    explicit=bool(re.match(r'^(?:quiero (?:una pieza|un flyer)|redacta(?:r)? (?:el|un) (?:cuerpo|texto)|el objetivo de (?:la pieza|este flyer) es|(?:conmemorativ[oa]|pieza(?: grafica)?|flyer|afiche) para (?:reconocer|agradecer|informar|invitar))\b',body))
    copied_reminder=bool(body and body==purpose and re.match(r'^recordar (?:cuando|donde|como|que)\b',body))
    # Frases del proceso editorial, no una prohibicion de temas sobre verificacion.
    process_phrases=('sin necesidad de confirmar hechos no verificables',
                     'los datos confirmados del brief','segun las instrucciones del prompt',
                     'datos ya compuestos','campos bloqueados','campos editables',
                     'proyecto de edicion','beneficios no confirmados',
                     'el mensaje se mantiene','la accion que se invita a compartir')
    source=normalized(' '.join(str(data.get(k) or '') for k in (
        'solicitud_original','tema','nombre','objetivo','informacion_adicional','informacion_pieza')))
    leaked_process=any(phrase in body and phrase not in source for phrase in process_phrases)
    if explicit or copied_reminder or leaked_process:
        return ['descripcion: el cuerpo describe el encargo; convertirlo en mensaje para el lector conservando los hechos, sin imponer CTA.']
    return []

GUIDANCE = '''Redacta para quien lee la pieza, con una voz universitaria clara, cercana, respetuosa y sobria. Mantén la función comunicativa solicitada: un taller sigue siendo un taller, un aviso comunica información y un reconocimiento expresa gratitud. Evita presentar la pieza como este material, esta información o el objetivo es cuando eso sustituye el mensaje al lector.
Desarrolla el sentido aportado por el usuario: para qué sirve la actividad, qué invita a compartir o qué se quiere comunicar. Puedes construir frases naturales desde esos datos, sin inventar programación, resultados garantizados, requisitos, servicios, beneficios ni mecanismos. Si no hay detalles para explicar cómo, no los fabriques. Un reconocimiento breve puede ser suficiente.
Las referencias de estilo orientan ritmo, cercanía y formas de dirigirse al público; no aportan hechos actuales. No copies sus nombres, fechas, dependencias, lemas, trámites ni condiciones. Las muestras de voz generales son opcionales: no las pegues si no encajan. Las reglas institucionales conservan su autoridad y no confirman hechos de eventos.
Conserva un subtítulo cuando aporte una idea distinta; no lo suprimas por defecto. Título obligatorio; cuerpo según propósito y contrato existente. CTA opcional: úsalo solo si ayuda y está sustentado; no conviertas un aviso o agradecimiento en convocatoria. Logística y dependencia siguen en sus cuadros separados. No enumeres instrucciones del brief ni repitas la misma información en cada campo.
Los antecedentes elegidos por el usuario siguen siendo opcionales y pasados; solo se pueden usar desde contenido_referencia y con su condición histórica identificada. No conviertas un ejemplo de estilo en antecedente factual. Estas pautas editoriales del proyecto no son una transcripción de normativa oficial.'''


def enabled(data):
    return data.get(FLAG) is True


def apply_guidance(data, payload, system):
    """Añade orientación sin sustituir campos factuales ni contratos previos."""
    if not enabled(data):
        return system
    payload['orientacion_editorial'] = dict(
        version='intencion_estilo_v2', tipo_solicitado=data.get('tipo_pieza'),
        proposito_confirmado=data.get('objetivo') or None,
        contenido_confirmado=data.get('informacion_pieza') or None,
        publico_confirmado=data.get('publico_objetivo') or None,
        estilo_sin_autoridad_factual=True, inventar_hechos=False, cta_obligatorio=False)
    if 'uso_datos_historicos' not in payload:
        from contexto_historico import enabled as history_enabled
        payload['uso_datos_historicos'] = dict(activado=history_enabled(data), opcional=True,
            criterio='Solo antecedentes elegidos en contenido_referencia; nunca hechos actuales por ser ejemplos de estilo.')
    return system+'\n'+GUIDANCE


def local_revision_context(data,messages,retrieved=(),rules=''):
    """Conservar orientación sin ampliar los campos que una revisión puede editar."""
    import copy
    import json
    from desarrollo_no_redundante import local_messages
    messages=local_messages(data,messages)
    if messages[-1].get('_unal_revision') or any(json.loads(messages[-1]['content']).get(key) is True for key in ('revision_desarrollo_v3','desarrollo_desde_tema')):
        from contrato_editorial import style_profile
        result=copy.deepcopy(messages);payload=json.loads(result[-1]['content'])
        payload['referencias_estilo']=[style_profile(d) for d in retrieved if d.get('tipo')!='resumen_guia_oficial']
        if rules:payload['reglas_adicionales']=rules
        result[-1]['content']=json.dumps(payload,ensure_ascii=False)
        return result
    if json.loads(messages[-1]['content']).get('revision_intencion_lector') is True:
        from contrato_editorial import make_messages
        result=copy.deepcopy(messages)
        payload=json.loads(result[-1]['content'])
        source=json.loads(make_messages(data,retrieved,rules)[-1]['content'])
        payload['contexto_editorial']={key:source[key] for key in (
            'referencias_estilo','reglas_institucionales','reglas_adicionales','antecedentes_elegidos','uso_datos_historicos') if key in source}
        result[-1]['content']=json.dumps(payload,ensure_ascii=False)
        return result
    from pedido_ordenado import enabled as ordered_enabled,local_revision
    if ordered_enabled(data):return local_revision(data,messages,retrieved,rules)
    if not enabled(data):
        return messages
    import copy
    import json
    from contrato_editorial import make_messages
    revised=copy.deepcopy(messages)
    payload=json.loads(revised[-1]['content'])
    if not isinstance(payload,dict):
        raise ValueError('La revisión localizada requiere un objeto JSON.')
    source=json.loads(make_messages(data,retrieved,rules)[-1]['content'])
    payload['contexto_estilo_revision']={key:source[key] for key in (
        'orientacion_editorial','referencias_estilo','reglas_institucionales',
        'reglas_adicionales','uso_datos_historicos') if key in source}
    revised[-1]['content']=json.dumps(payload,ensure_ascii=False)
    revised[0]['content']+='\n'+GUIDANCE+'\nEn esta revisión conserva el alcance original: edita solo los campos autorizados y respeta los campos bloqueados. La orientación de estilo no permite ampliar esos permisos.'
    return revised
