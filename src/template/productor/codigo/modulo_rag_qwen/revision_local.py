"""Revisiones acotadas: el modelo propone cambios y el programa protege el resto."""
import json
from cobertura_contenido import concept_omissions,requirements,normalized,reader_detail,editorial_context

FIELDS=('titulo','subtitulo','descripcion','cta','lema')


def revision_schema(spec):
    properties={field:dict(type='string' if field=='titulo' else ['string','null']) for field in spec['edits']}
    if spec.get('sparse_topic'):
        for field,limit in (('descripcion',420),('subtitulo',140),('cta',140)):
            if field in properties:properties[field]['maxLength']=limit
    return dict(type='object',properties=properties,required=list(spec['edits']),additionalProperties=False)


def proposal_schema(spec,data=None):
    """Formato familiar del redactor; permisos se aplican tras parsear."""
    from generacion_inicial import content_schema
    result=content_schema()
    for field in spec['edits']:
        if field not in result['properties']:
            result['properties'][field]=dict(type=['string','null']);result['required'].append(field)
    # La restricción numérica se aplica por tokens al generar, no con regex
    # por carácter: la variante regex resultó demasiado lenta en este entorno.
    return result


def enabled(data):
    from contexto_historico import enabled as historical_enabled
    return bool(data.get('brief_editorial',{}).get('content_contract',{}).get('localized_revision')) and not historical_enabled(data)


def revision_spec(data,content,audit=None):
    from distribucion_editorial import distribution_issues
    from auditoria_editorial import factual_alerts
    from desarrollo_editorial import needs_body,development_issues,title_is_brief_copy
    edits={}
    def replace(field,reason):
        edits.setdefault(field,dict(mode='replace',reasons=[],facts_to_add=[]))['mode']='replace'
        edits[field]['reasons'].append(reason)
    alerts=factual_alerts(data,content)
    for alert in alerts:replace(alert['campo'],alert['motivo'])
    for issue in distribution_issues(data,content):replace(issue.split(':',1)[0],issue)
    for issue in development_issues(data,content):replace('descripcion',issue)
    from calidad_redaccion import voice_notes
    for issue in voice_notes(data,content):
        replace(issue.split(':',1)[0],issue)
        if issue.startswith('subtitulo: valorar'):
            replace('cta','Proponer una acción útil distinta del cuerpo, o null si ya se comunica; no inventar trámites.')
    if title_is_brief_copy(data,content.get('titulo')):replace('titulo','Transformar el pedido en un encabezado para el lector.')
    if development_issues(data,content):
        # Ofrecer al redactor los campos vacíos, sin exigir que rellene todos.
        for field in ('subtitulo','cta'):
            if not content.get(field):replace(field,'Proponer si añade enfoque o una acción pertinente; null si no aporta, sin inventar condiciones.')
    from orientacion_editorial import reader_message_issues
    for issue in reader_message_issues(data,content):replace(issue.split(':',1)[0] if issue.split(':',1)[0] in FIELDS else 'descripcion',issue)
    from desarrollo_no_redundante import observations
    for issue in observations(data,content):replace(issue.split(':',1)[0],issue)
    contract=data.get('brief_editorial',{}).get('content_contract',{})
    for field,limit in (('descripcion',contract.get('description_max_chars',360)),('subtitulo',90)):
        if len(content.get(field) or '')>limit:replace(field,'Reescribir más breve conservando hechos y voz, sin truncar.')
    if needs_body(data) and not content.get('descripcion'):replace('descripcion','Desarrollar el cuerpo necesario para el lector.')
    if not content.get('titulo'):replace('titulo','Conservar el nombre confirmado o identificar el asunto.')
    if isinstance(audit,dict):
        for issue in audit.get('editorial_issues',[]):replace(issue.split(':',1)[0] if issue.split(':',1)[0] in FIELDS else 'descripcion',issue)
        for row in audit.get('evaluaciones',[]):
            if row.get('estado')=='no_respaldado' and row.get('campo') in FIELDS:replace(row['campo'],row.get('motivo','Dato sin respaldo.'))
        if audit.get('missing_purpose'):replace('descripcion','Recuperar el propósito confirmado sin inventar hechos.')
    missing={m['id'] for m in concept_omissions(data,content)}
    if isinstance(audit,dict):missing.update(m['id'] for m in audit.get('missing_confirmed_data',[]) if isinstance(m,dict) and 'id' in m)
    shown=normalized(' '.join(content.get(k) or '' for k in FIELDS))
    if any(normalized(v) not in shown for v in data.get('actividades',[])):missing.add('actividades')
    for item in requirements(data):
        if item['id'] not in missing:continue
        field='subtitulo' if item['id']=='publico_objetivo' and not content.get('subtitulo') else 'descripcion'
        if item['id']=='accion_participacion' and not content.get('cta'):field='cta'
        if field not in edits:
            edits[field]=dict(mode='append' if content.get(field) else 'replace',reasons=[],facts_to_add=[])
        edits[field]['reasons'].append('Incorporar este dato una sola vez; no repetirlo en los otros campos.')
        edits[field]['facts_to_add'].append(item)
    separate=[]
    from contexto_historico import enabled as history_enabled
    if not history_enabled(data) and set(edits)=={'descripcion'}:
        separate=[key for key in ('fecha','hora','lugar','dependencia')
                  if any(issue.startswith('descripcion: repite '+key+',') for issue in distribution_issues(data,content))]
    from calidad_redaccion import has_content_detail,brief_recognition
    return dict(version='localized-revision-v2',edits=edits,separate_logistics=separate,
                sparse_topic=needs_body(data) and (not has_content_detail(data) or brief_recognition(data)),
                requires_factual_rewrite=bool(alerts or (isinstance(audit,dict) and audit.get('valid') is False and edits)),
                locked_fields=[k for k in FIELDS if k not in edits],
                description_max_chars=contract.get('description_max_chars',360))


def messages(data,content,spec,error=''):
    from desarrollo_editorial import development_issues,needs_body
    from calidad_redaccion import voice_notes,scope_alerts,voice_system,registration_notice
    from calidad_redaccion import BODY_CTA_PREFIX_NOTE
    if (set(spec['edits'])=={'descripcion'} and spec['edits']['descripcion']['mode']=='replace'
            and BODY_CTA_PREFIX_NOTE in spec['edits']['descripcion']['reasons']):
        # Priorizar el contrato concreto frente a las pautas generales. No
        # volver a ofrecer la frase defectuosa como contenido para copiar.
        payload=dict(desarrollo_desde_tema=True,
            datos_confirmados={k:reader_detail(data[k]) for k in
            ('tema','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','actividades') if data.get(k)},
            textos_bloqueados={k:content.get(k) for k in spec['locked_fields']},
            campos_editables=spec['edits'],campos_bloqueados=spec['locked_fields'])
        if error:payload['error_a_corregir']=error
        system='''Eres redactor universitario. Devuelve solo JSON con la clave descripcion. Escribe uno o dos enunciados completos y naturales que comuniquen el proposito confirmado al lector, conservando el publico y quien lidera cuando se aportan. Usa tono cercano, claro y sobrio.
El titulo y el CTA ya se muestran en campos propios: no los copies dentro del cuerpo ni los devuelvas. No redactes el encargo en infinitivo. Usa solo los hechos aportados; no anuncies metodologia practica, herramientas, temario, beneficios, gratuidad ni inscripciones no confirmadas. Fecha, hora, lugar y dependencia se presentan aparte. No publiques notas internas ni expliques la correccion. Evita repetir una idea para alargarla. Termina la frase y cierra el JSON.'''
        return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    from orientacion_editorial import reader_message_issues
    if spec.get('sparse_topic') and all(rule['mode']=='replace' for rule in spec['edits'].values()):
        from mensajes_redactor import sparse_messages
        return sparse_messages(data,content,spec,error)
    if development_issues(data,content) or voice_notes(data,content) or scope_alerts(data,content) or reader_message_issues(data,content) or spec.get('requires_factual_rewrite') or (registration_notice(data) and spec.get('edits')):
        payload=dict(desarrollo_desde_tema=True,datos_confirmados={k:data[k] for k in ('tema','nombre','tipo_pieza','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','accion_participacion','actividades') if data.get(k)},
            campos_editables=spec['edits'],textos_bloqueados={k:content.get(k) for k in spec['locked_fields']},
            datos_a_conservar_en_el_texto=requirements(data),error_a_corregir=error)
        system=voice_system(data)
        from proposito_textual import contract as purpose_contract,GUIDANCE as PURPOSE_GUIDANCE
        payload['contrato_proposito']=purpose_contract(data)
        system+='\n'+PURPOSE_GUIDANCE
        from contexto_institucional import context
        payload['identidad_institucional_del_proyecto']=context(data)
        from contrato_editorial import factual_references
        payload['antecedentes_elegidos']=factual_references(data)
        payload['cuerpo_obligatorio']=needs_body(data)
        payload['presupuesto_breve']=spec.get('sparse_topic',False)
        append_fields={field:content.get(field) for field,rule in spec['edits'].items() if rule['mode']=='append'}
        if append_fields:
            payload['borradores_para_completar_no_son_hechos']=append_fields
            system+=' Para cada campo con mode=append conserva EXACTAMENTE al principio su texto en borradores_para_completar_no_son_hechos y añade sólo el dato confirmado asignado. Ese borrador no es una fuente de hechos nuevos.'
        if spec.get('sparse_topic'):
            system='''Corrige solo los campos de campos_editables y devuelve un unico JSON con esas claves. Los textos_bloqueados no se devuelven ni se cambian. Escribe en español, con voz universitaria clara, cercana y sobria. Para descripcion, una frase completa que comunique la accion solicitada al lector. Para subtitulo y cta, una frase breve que añada algo distinto, o null. Mantener el asunto en una frase nueva es valido; no copies otro campo completo. Usa solo datos_confirmados y antecedentes_elegidos como hechos. Los motivos de correccion son instrucciones, no texto publico. No añadas destinatarios, procedimientos ni promesas. No expliques ni definas un programa del que solo se dio el nombre. Cierra el JSON tras responder los campos editables.'''
            system+='\n'+PURPOSE_GUIDANCE
        return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    from desarrollo_no_redundante import enabled as development_enabled
    if development_enabled(data) and set(spec['edits'])=={'descripcion'} and spec['edits']['descripcion']['mode']=='replace' and not spec.get('separate_logistics'):
        from contrato_editorial import factual_references
        payload=dict(revision_desarrollo_v3=True,
            datos_confirmados={k:data[k] for k in ('tema','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','accion_participacion','actividades') if data.get(k)},
            contenido_referencia=factual_references(data),
            textos_bloqueados={k:content.get(k) for k in spec['locked_fields']},
            campos_editables=spec['edits'],campos_bloqueados=spec['locked_fields'],
            datos_a_conservar_en_el_texto=requirements(data),
            descripcion_max_chars=spec['description_max_chars'])
        if error:payload['error_a_corregir']=error
        system='''Redacta sólo el cuerpo que leerá el público de una pieza universitaria. Devuelve exclusivamente JSON con descripcion: texto o null si realmente no hace falta cuerpo.
Usa español claro, natural, cercano y sobrio. Comunica el propósito o la información confirmada en una o dos frases, sin copiar el encargo en infinitivo. El propósito indicado es la única fuente de objetivos: no añadas otras metas, beneficios, resultados ni condiciones para alargarlo.
El título, el subtítulo y el CTA están bloqueados: no los devuelvas ni los repitas. Conserva la información sustantiva que deba comunicar este cuerpo. Si hay una información de cierre, cambio o mantenimiento, comunícala; no la sustituyas por una invitación. Si el encargo es agradecer, reconoce la participación ya confirmada sin anunciar una nueva actividad.
No expliques tus instrucciones ni el proceso editorial. Fecha, hora, lugar y dependencia ya van en otros bloques. Mantén frases completas sin rellenar ni truncar. Respeta las razones concretas del campo editable.'''
        return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    from orientacion_editorial import reader_message_issues
    if set(spec['edits'])=={'descripcion'} and not spec.get('separate_logistics') and not reader_message_issues(data,content):
        from contrato_editorial import factual_references
        payload=dict(revision_intencion_lector=True,
            datos_confirmados={k:data[k] for k in ('tema','nombre','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','accion_participacion','actividades') if data.get(k)},
            contenido_referencia=factual_references(data),
            textos_bloqueados={k:content.get(k) for k in spec['locked_fields']},
            campos_editables=spec['edits'],campos_bloqueados=spec['locked_fields'],
            descripcion_max_chars=spec['description_max_chars'])
        if error:payload['error_a_corregir']=error
        system='''Redacta el cuerpo de una pieza universitaria desde los datos aportados. Escribe una o dos frases claras y cercanas para invitar o informar segun el proposito. Menciona expresamente el publico confirmado y comunica el proposito. Usa unicamente datos_confirmados y contenido_referencia, sin agregar promesas ni condiciones. El titulo y el CTA ya se muestran en textos_bloqueados: no repitas sus textos ni sus instrucciones. No describas tu trabajo ni el proceso de verificacion. Devuelve exclusivamente JSON con descripcion: texto o null si el cuerpo no es necesario. La extension indicada orienta la brevedad; conserva frases completas.'''
        if spec['edits']['descripcion']['mode']=='append':
            payload['borrador_no_es_evidencia']=content.get('descripcion')
            system+=' Para mode=append conserva EXACTAMENTE el texto original al principio y agrega solo el dato asignado.'
        return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    from orientacion_editorial import reader_message_issues
    if (reader_message_issues(data,content) or spec.get('separate_logistics')) and set(spec['edits'])=={'descripcion'}:
        system='''Convierte la intencion editorial en el mensaje final de una pieza universitaria. Devuelve SOLO JSON con descripcion (una frase en espanol).
La intencion es una instruccion para ti, no el texto que debes publicar. Comunica directamente la informacion disponible al lector con una oracion completa. No describas lo que se busca recordar, informar o redactar. No copies la intencion en infinitivo. No inventes condiciones ni beneficios.
El titulo y los cuadros de fecha, hora, lugar y dependencia ya comunican esos datos: no los repitas ni enumeres. Usa el asunto confirmado para formular el aviso. Conserva la voz universitaria clara, natural y sobria. No anadas CTA ni otros campos; los campos bloqueados permanecen intactos.'''
        payload=dict(revision_intencion_lector=True,
            intencion_comunicativa=dict(proposito=data.get('objetivo'),tipo=data.get('tipo_pieza')),
            datos_confirmados={k:data[k] for k in ('tema','nombre','publico_objetivo','actividades','accion_participacion') if data.get(k)},
            datos_ya_compuestos=[k for k in ('fecha','hora','lugar','dependencia') if data.get(k)],
            campos_editables=spec['edits'],campos_bloqueados=spec['locked_fields'],
            encabezado_ya_compuesto=content.get('titulo'),descripcion_max_chars=spec['description_max_chars'])
        from distribucion_editorial import body_facts
        payload['datos_confirmados'].update(body_facts(data,('informacion_adicional','informacion_pieza')))
        payload['datos_a_conservar_en_el_texto']=[dict(item,detalle=body_facts(dict(data,detalle=item['detalle']),('detalle',)).get('detalle','')) for item in requirements(data)]
        if spec.get('separate_logistics'):
            system+='\nLa descripcion anterior repetia cuadros ya compuestos. Redacta un mensaje complementario sobre el asunto y su finalidad, sin reproducir datos de agenda ni el encabezado. No tienes que alargarlo: si solo hay un aviso de atencion, una frase breve y directa basta. No inventes tramites, servicios, requisitos, plazos, consejos ni acciones adicionales.'
            from desarrollo_editorial import needs_body
            from cobertura_contenido import is_editorial_purpose_copy
            substantive=any(data.get(key) and not is_editorial_purpose_copy(data,key) for key in ('informacion_adicional','informacion_pieza','actividades','accion_participacion'))
            optional=not needs_body(data) and not data.get('brief_editorial',{}).get('content_contract',{}).get('description_required') and not requirements(data) and not substantive
            payload['cuerpo_opcional_sin_informacion_adicional']=optional
            if optional:
                system='''Esta revision corresponde a un aviso informativo ya completo en el encabezado y los cuadros de datos. No hay informacion adicional para el cuerpo y el contrato no lo exige. Devuelve SOLO {"descripcion":null}. No redactes una frase sobre este aviso ni un recordatorio generico. No cambies los campos bloqueados; los datos confirmados se conservan en sus propios cuadros.'''
        from contrato_editorial import factual_references
        payload['contenido_referencia']=factual_references(data)
        if error:payload['error_a_corregir']=error
        return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    system='''Revisa de forma localizada un borrador universitario. Devuelve SOLO un objeto JSON con las claves indicadas en campos_editables, sin otras claves. Cada valor será el texto final de ese campo, no instrucciones ni una explicación.
El borrador orienta la voz; no es una fuente de hechos. Usa solo los datos confirmados y corrige los problemas señalados. Conserva el estilo cercano y concreto del borrador. No lo conviertas en una nota de prensa ni describas el trabajo editorial. Evita frases vacías y no copies el título dentro del cuerpo.
Para mode=append: conserva EXACTAMENTE el texto original del campo al principio y añade únicamente una frase o cláusula breve con el dato asignado. No reformules la parte conservada. Para mode=replace: corrige ese campo manteniendo sus partes útiles cuando sea posible. Nunca devuelvas ni cambies campos bloqueados.
Cada dato asignado se comunica una sola vez. Si el público va en el subtítulo, no lo vuelvas a enumerar en el cuerpo. Los expertos pueden mencionarse brevemente en el cuerpo. Fecha, hora, lugar y dependencia se muestran en cuadros separados; no los añadas aquí. No inventes nombres de expertos, programación, requisitos, gratuidad o inscripciones. CTA opcional; una invitación general a asistir no implica registro. Subtítulo máximo 90 caracteres; cuerpo dentro del límite indicado. Conserva frases completas y el tono del borrador.'''
    system+='\nCorrige tildes y mayusculas de los campos editables sin cambiar palabras del nombre confirmado. El proposito del cuerpo se desarrolla solo desde los hechos aportados; no prometas resultados. Los datos ya compuestos aparte cuentan como comunicados aunque aparezcan tambien dentro de un detalle mixto del checklist.'
    payload=dict(tipo_actividad=data.get('tipo_pieza'),tema=data.get('tema'),nombre_confirmado=data.get('nombre'),
                 datos_confirmados={k:reader_detail(data[k]) for k in ('tema','nombre','informacion_adicional','informacion_pieza','publico_objetivo','objetivo','accion_participacion','actividades') if data.get(k)},
                 contexto_editorial=editorial_context(data),
                 accion_confirmada=data.get('accion_participacion') or None,
                 borrador_no_es_evidencia={k:content.get(k) for k in FIELDS},
                 campos_editables=spec['edits'],campos_bloqueados=spec['locked_fields'],
                 descripcion_max_chars=spec['description_max_chars'])
    if error:payload['error_a_corregir']=error
    return [dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]


def apply_patch(data,content,patch,spec):
    proposal=dict(patch) if isinstance(patch,dict) else patch
    projection=[]
    if isinstance(patch,dict) and spec.get('sparse_topic') and set(spec['edits'])<=set(patch) and set(patch)<=set(FIELDS):
        projection=[field for field in patch if field not in spec['edits']]
        patch={field:patch[field] for field in spec['edits']}
    if not isinstance(patch,dict) or set(patch)!=set(spec['edits']):
        raise ValueError('La revisión debe devolver exactamente estos campos: '+', '.join(spec['edits']))
    result=dict(content)
    for field,rule in spec['edits'].items():
        value=patch[field]
        if value is not None and not isinstance(value,str):raise ValueError('Campo de revisión sin texto o null: '+field)
        if rule['mode']=='append' and (not isinstance(value,str) or not value.startswith(content.get(field) or '')):
            raise ValueError('Conservar exactamente el principio original de '+field+'; solo añadir el dato asignado.')
        result[field]=value
    from calidad_redaccion import deduplicate_optional
    result,dedup_trace=deduplicate_optional(data,result,editable=spec['edits'])
    from common import check_content
    check_content(data,dict(result))
    from orientacion_editorial import reader_message_issues
    if reader_message_issues(data,result):
        raise ValueError('La revision conserva comentarios del encargo o del proceso en el cuerpo; mantener pendiente.')
    from distribucion_editorial import distribution_issues
    targeted={reason for rule in spec['edits'].values() for reason in rule.get('reasons',[])}
    from desarrollo_no_redundante import enabled as development_enabled
    if development_enabled(data):
        introduced=set(distribution_issues(data,result))-set(distribution_issues(data,content))
        if introduced:
            raise ValueError('Conservar el original: la revisión introduce nuevas repeticiones: '+'; '.join(sorted(introduced)))
    from calidad_redaccion import duplicate_body_cta
    remaining=[issue for issue in distribution_issues(data,result)+duplicate_body_cta(data,result) if issue in targeted]
    if remaining and not spec.get('separate_logistics'):
        raise ValueError('Revision editorial pendiente: conserva la repeticion que debia corregir: '+'; '.join(remaining))
    if spec.get('separate_logistics'):
        from distribucion_editorial import distribution_issues
        unresolved=[issue for issue in distribution_issues(data,result)
                    if any(issue.startswith('descripcion: repite '+key+',') for key in spec['separate_logistics'])]
        if unresolved:raise ValueError('La revisión todavía repite datos de sus cuadros: '+'; '.join(unresolved))
    return result,dict(version=spec['version'],spec=spec,changed_fields=[k for k in FIELDS if (result.get(k) or '')!=(content.get(k) or '')],
                       normalizacion_copia_generada=dedup_trace,
                       locked_fields_unchanged=all((result.get(k) or '')==(content.get(k) or '') for k in spec['locked_fields']),
                       generated_patch=patch,model_proposal=proposal,discarded_noneditable_fields=projection,
                       source='modelo local; unión y comprobación por programa')
