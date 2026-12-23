"""Edicion automatica desde hechos: no convierte advertencias en filtros del corpus."""
import json
import re
import unicodedata
from contrato_editorial import FIELDS,factual_references,style_profile
from contexto_historico import enabled,references
from distribucion_editorial import distribution_issues,body_facts,compact_optional_copy
from desarrollo_editorial import needs_body,TONE_GUIDANCE

def canonical(value):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',str(value or '').casefold()) if not unicodedata.combining(c)).split())

def editorial_notes(data,content):
    copy=' '.join(str(content.get(k) or '') for k in ('subtitulo','descripcion','cta'))
    plain=canonical(copy);notes=[]
    notes.extend(distribution_issues(data,content))
    if needs_body(data) and not str(content.get('descripcion') or '').strip():
        notes.append('Desarrollar el cuerpo del evento desde el tema confirmado; el usuario aporta los datos esenciales, no tiene que redactar la pieza.')
    if data.get('es_evento') is True and re.search(r'^evento para\b|[,;]\s*incluye\b', canonical(content.get('descripcion'))):
        notes.append('El cuerpo copia el pedido: redactar una invitacion al lector desde el tema, no una descripcion del encargo.')
    if re.search(r'\b(?:mensaje conmemorativo|invita a estudiantes|no se anuncia un evento|con el objetivo de presentar un antecedente)\b',plain):
        notes.append('Redactar el mensaje para el destinatario, no copiar instrucciones sobre lo que debe hacer la pieza.')
    if len(content.get('cta') or '')>100:
        notes.append('Valorar un CTA mas breve que indique accion y mecanismo; sigue siendo opcional.')
    purpose=canonical(' '.join(str(data.get(k) or '') for k in ('objetivo','tema')))
    if enabled(data) and references(data) and re.search(r'antecedent|histori|memoria|recordar',purpose):
        if 'antecedente' in plain or not content.get('descripcion'):
            notes.append('Explicar el hecho historico elegido con una frase concreta: un ano o la palabra antecedente no cuentan que sucedio. No convertirlo en conmemoracion si no se solicito.')
    return notes

def refine_editorial(data,content,generate,style_references=()):
    from revision_local import enabled as local_enabled,revision_spec,messages,apply_patch
    if local_enabled(data) and not enabled(data):
        spec=revision_spec(data,content)
        if not spec['edits']:return dict(content),dict(used=False,policy=spec['version'],locked_fields_unchanged=True)
        try:
            result,trace=apply_patch(data,content,json.loads(generate(messages(data,content,spec))),spec)
            trace.update(used=True,unresolved_distribution=distribution_issues(data,result))
            return result,trace
        except (ValueError,TypeError,KeyError) as exc:
            return dict(content),dict(used=True,policy=spec['version'],error=str(exc),original_preserved=True)
    content,initial_compaction=compact_optional_copy(data,content)
    preserved_subtitle=content.get('subtitulo')
    if preserved_subtitle and distribution_issues(data,dict(titulo=content.get('titulo'),subtitulo=preserved_subtitle)):
        preserved_subtitle=None
    notes=editorial_notes(data,content)
    if not notes:return dict(content),dict(used=False,notes=[],compaction=initial_compaction)
    # Contrato acotado: repetir todo el contrato del generador diluia esta tarea
    # y Qwen volvia a describir las instrucciones, incluso despues de advertirlo.
    system='''Redacta en espanol el mensaje que leera el publico de una pieza universitaria, con tono claro y respetuoso. El titulo y el bloque de datos ya estan compuestos. Devuelve SOLO JSON con subtitulo, descripcion y cta; cada valor es texto o null. No devuelvas titulo.
Escribe el mensaje directamente: nunca expliques que la pieza busca presentar algo. Usa solo los hechos aportados, sin inventar torneos, ediciones, organizadores, inscripciones ni beneficios. No repitas el titulo. Fecha, hora y lugar actuales ya aparecen en bloque_datos_ya_disponible: no los repitas en estos tres campos. Un CTA es opcional; si aporta, indica brevemente la accion o canal confirmados. No impongas CTA a una pieza informativa o conmemorativa.
Si hay antecedentes elegidos y se pide comunicarlos, narra QUE OCURRIO y CUANDO, en pasado. No lo sustituyas por expresiones como antecedente de 2023, presentar un antecedente o conmemoracion del antecedente. Una jornada previa no confirma que el encuentro actual sea una nueva edicion. Conserva la diferencia entre pasado y presente. Subtitulo maximo 90 caracteres. Descripcion maximo 360 caracteres. No trunques frases ni hechos.'''
    current=body_facts(data,FIELDS)
    payload=dict(datos_actuales=current,contenido_referencia=factual_references(data),encabezado_ya_compuesto=True,
        observaciones_editoriales=notes,campos_ya_compuestos=[k for k in ('fecha','hora','lugar','dependencia') if data.get(k)])
    # El cuerpo necesita conocer el asunto aunque el nombre se maquete aparte.
    # body_facts elimina nombres ya compuestos para no repetirlos: no permitir
    # que esa limpieza deje al editor sin el tema del evento.
    payload['asunto_confirmado']=data.get('tema') or data.get('nombre')
    payload['titulo_actual_ya_compuesto']=content.get('titulo')
    payload['muestras_de_voz_no_hechos_del_evento']=[dict(id=r.get('id'),fragmentos=style_profile(r)['muestra_de_voz_general']) for r in style_references if style_profile(r)['muestra_de_voz_general']][:2]
    system+='\nLa dependencia se presenta como credito en una franja inferior; no la incluyas en la prosa. Conserva el subtitulo complementario, incluido un publico especifico cuando aporta informacion; va separado de la descripcion. Descripcion: comunica el valor o la informacion principal para el lector en una frase directa, preferiblemente breve; no expliques el objetivo de la pieza. El mecanismo confirmado puede ir en CTA. Los campos ya compuestos no necesitan copiarse ni explicarse.'
    system+='\nEl subtitulo es opcional, pero debe conservarse cuando aporta enfoque o informacion complementaria: no lo elimines por reducir cuadros. Va en su propio cuadro, separado del cuerpo. Solo usa null si falta o repite literalmente el encabezado, o requiere corregir datos. En una invitacion, escribe una frase dirigida al lector sobre lo que podra hacer o compartir; no empieces descripcion nombrando el evento. Conserva la accion_participacion confirmada: si menciona SIBU u otro canal, debe aparecer en CTA o descripcion. Puedes dejar CTA=null solo si no se pierde el mecanismo de participacion en el conjunto. No omitas un canal confirmado para abreviar.'
    system+='\n'+TONE_GUIDANCE
    if needs_body(data):system+='\nEn esta pieza descripcion no puede ser null ni vacia: desarrolla el mensaje del evento desde el tema confirmado.'
    if data.get('es_evento') is True:
        current.pop('informacion_pieza',None)
        system='''Eres redactor de una pieza universitaria. Escribe SOLO JSON con subtitulo, descripcion y cta.
descripcion: obligatoria. Redacta una o dos frases breves dirigidas al publico indicado, sobre el asunto confirmado. Puedes proponer una invitacion creativa a participar, compartir o encontrarse; no toda frase creativa necesita estar escrita literalmente en el pedido. Usa lenguaje concreto, natural, cercano y sobrio, con el ritmo de las muestras de voz del corpus. Maximo 360 caracteres. Redacta el mensaje final que se publicaria, no una explicacion del trabajo editorial.
subtitulo: una idea complementaria breve; null si la invitacion ya queda expresada en el cuerpo.
cta: opcional. En una convocatoria puedes invitar a participar o asistir sin inventar un procedimiento. Si hay un mecanismo confirmado, conservalo. No anuncies registro, inscripciones, requisitos ni enlaces no aportados; si no aporta nada distinto, usa null.
Los nombres de campos del JSON son etiquetas tecnicas: nunca los escribas como parte del mensaje. Lee sus VALORES, no conviertas una clave en nombre de actividad. Conserva el publico confirmado en el cuerpo. El encabezado identifica el evento; no hace falta repetirlo literalmente.
Autoridad factual: los valores actuales y el material factual elegido. Las muestras del corpus orientan la voz, no confirman hechos del evento. Fecha, hora, lugar y dependencia se componen en cuadros separados. No inventes disciplinas, programacion o modalidades especificas cuando no se aportaron. Esto no impide usar una invitacion creativa general.'''
    purpose=canonical(' '.join(str(data.get(k) or '') for k in ('objetivo','tema')))
    historical_mode=bool(enabled(data) and references(data) and re.search(r'antecedent|histori|memoria|recordar',purpose))
    if historical_mode:
        # Separar el resumen pasado del objetivo editorial y de los datos del
        # nuevo evento: combinarlos produjo la misma invencion en cada intento.
        system='''Redacta en espanol tres campos de una pieza universitaria. Devuelve SOLO JSON con subtitulo, descripcion y cta. El titulo y los datos actuales ya estan compuestos.
descripcion: una frase en pasado que cuenta el hecho concreto registrado en antecedentes_elegidos: QUE OCURRIO y CUANDO. No lo sustituyas por la palabra antecedente ni describas la intencion de la pieza. No agregues hechos, publicos ni ediciones. No conectes el hecho pasado con una conmemoracion ni una nueva edicion del evento actual. Conserva los participantes historicos que constan en la fuente. Maximo 360 caracteres sin truncar.
subtitulo: null si repite el titulo o no aporta un hecho adicional confirmado.
cta: opcional; puedes orientar brevemente accion_actual_confirmada sin agregar condiciones, fechas, publicos, inscripciones ni canales. Si no aporta, null. No copies los datos de participacion del pasado al presente.'''
        payload=dict(antecedentes_elegidos=references(data),titulo_actual_ya_compuesto=content.get('titulo'),
            accion_actual_confirmada=data.get('accion_participacion') or None)
    limit=data.get('brief_editorial',{}).get('content_contract',{}).get('description_max_chars')
    if isinstance(limit,int) and not isinstance(limit,bool) and limit>0:
        payload['descripcion_max_chars']=limit
    from cobertura_contenido import requirements,check_concepts
    payload['datos_a_conservar_en_el_texto']=requirements(data)
    system+='\nAntes de entregar, verifica datos_a_conservar_en_el_texto: todos sus colectivos y detalles deben aparecer entre subtitulo, descripcion y CTA. No hay otro cuadro que los añada. En particular, una invitacion generica no comunica los invitados ni el publico. Conserva estos hechos al acortar el cuerpo, sin repetir el titulo ni la logistica. Los campos opcionales pueden seguir en null si no se pierde informacion.'
    messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
    raw=generate(messages)
    try:
        value=json.loads(raw)
        if not isinstance(value,dict):raise ValueError('La edicion debe ser un objeto JSON.')
        if any(k not in value or (value[k] is not None and not isinstance(value[k],str)) for k in ('subtitulo','descripcion','cta')):
            raise ValueError('La edicion requiere subtitulo, descripcion y cta como texto o null.')
        final=dict(content,**{k:value[k] for k in ('subtitulo','descripcion','cta')})
        if preserved_subtitle:final['subtitulo']=preserved_subtitle
        final,compaction=compact_optional_copy(data,final)
        check_concepts(data,final)
        return final,dict(used=True,notes=notes,before=dict(content),after=dict(final),factual_approval=False,
            pending_notes=editorial_notes(data,final),mode='historical_fact' if historical_mode else 'general',
            policy='distribucion-editorial-v2',unresolved_distribution=distribution_issues(data,final),compaction=initial_compaction+compaction,
            subtitle_preserved=bool(preserved_subtitle))
    except (ValueError,TypeError) as exc:
        return dict(content),dict(used=True,notes=notes,error=str(exc),factual_approval=False)
