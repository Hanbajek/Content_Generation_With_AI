"""Desarrollar el mensaje de eventos sin confundir creatividad con nuevos hechos."""
import re
import unicodedata


def normalized(value):
    value=''.join(c for c in unicodedata.normalize('NFD',str(value or '').casefold()) if not unicodedata.combining(c))
    return ' '.join(re.findall(r'\w+',value))


def invitation_intent(data):
    """La finalidad editorial no depende de que el parser conozca la logística."""
    if not any(data.get(k) for k in ('tema','nombre','solicitud_original')):return False
    purpose=normalized(' '.join(str(data.get(k) or '') for k in ('tipo_pieza','objetivo','solicitud_original')))
    return bool(re.search(r'\b(?:invitacion|invitar|taller|conferencia)\b',purpose))


def misread_request_name(data):
    name=data.get('nombre') or ''
    return bool(name and normalized(name)==normalized(data.get('solicitud_original'))
        and title_is_brief_copy(dict(data,nombre=''),name))


def needs_body(data):
    contract=data.get('brief_editorial',{}).get('content_contract',{})
    if contract.get('description_required'):
        return True
    from instrucciones_editoriales import requested_body
    source=normalized(' '.join(str(data.get(k) or '') for k in ('tipo_pieza','tema','solicitud_original')))
    header_only=bool(re.search(r'\b(?:solo|solamente|unicamente) (?:el |un )?titulo\b',source))
    informative=bool(re.search(r'\b(?:encuestas?|inscripciones?|convocatorias?)\b',source))
    return not header_only and (data.get('es_evento') is True or invitation_intent(data) or informative or requested_body(data))


def development_issues(data,content):
    """Sólo detecta ausencia o copia nominal; no puntúa creatividad con una longitud."""
    if not needs_body(data):return []
    body=normalized(content.get('descripcion'))
    if not body:return ['descripcion: desarrollar un mensaje para el lector desde el tema; no dejar el cuerpo vacío.']
    stop={'el','la','los','las','un','una','de','del','en','para','a','con','y','su','sus','se','que','al','acerca','sobre'}
    words=lambda text:set(normalized(text).split())-stop
    # Una etiqueta de actividad o un recorte del pedido no es un cuerpo redactado.
    labels=[content.get('titulo'),data.get('tema'),data.get('tipo_pieza')]
    if any(words(body) and words(body)<=words(label) for label in labels if label):
        return ['descripcion: sólo repite el título o la etiqueta de actividad; redactar una frase dirigida al lector que desarrolle el tema, sin inventar condiciones.']
    return []


DEVELOPMENT_GUIDANCE='''El usuario aporta un encargo, no necesariamente el texto final. En talleres, conferencias e invitaciones desarrolla una propuesta aunque sólo recibas el tema: título breve, cuerpo con una o dos frases completas y una idea pertinente al asunto. No devuelvas como cuerpo la etiqueta del evento ni una repetición del título. Puedes expresar una invitación general a explorar el tema, compartir preguntas o participar; esto es redacción editorial, no una promesa de programación ni resultados. Propón un subtítulo que añada enfoque y un CTA breve cuando ayuden a esta invitación. No los dejes vacíos por el solo hecho de que el usuario no los escribió; tampoco los fuerces si duplican el mensaje. Un CTA general de asistencia o participación no requiere inventar inscripción, enlace, horario, lugar ni cupos. En avisos puramente informativos o conmemorativos, subtítulo y CTA siguen siendo opcionales. No inventes públicos, organizadores, beneficios ni temas específicos del programa. Estas son orientaciones del proyecto, no una norma oficial.'''


TONE_GUIDANCE = '''Desarrolla el mensaje a partir del tema aunque el usuario no haya escrito el cuerpo. En una pieza de evento, redacta un cuerpo util para el lector: una o dos frases que inviten a vivir la actividad confirmada y expliquen su sentido de encuentro. No te limites a convertir el pedido en titulo y dejar descripcion vacia. Distingue desarrollo editorial de hechos nuevos: puedes formular una invitacion a compartir, jugar, aprender o encontrarse cuando corresponde al tema; no prometer resultados, servicios, premios, cupos, gratuidad, inscripciones, disciplinas ni publicos que no se aportaron.
Usa una voz universitaria cercana, sobria e inclusiva, con frases naturales y vocabulario concreto del tema. Evita publicidad comercial, superlativos, frases vacias y expresiones como una experiencia inolvidable. El titulo identifica el acontecimiento y puede invitar a vivirlo: conserva el nombre confirmado y combina el asunto con una idea breve cuando ayude. No copies la sintaxis del pedido (una pieza de, evento para, incluye, tal dia). No hace falta repetir todo el tema en el titulo: distribuyelo entre titulo, subtitulo y cuerpo. Un subtitulo complementario se conserva en un cuadro propio. Fecha, hora, lugar y dependencia ya tienen cuadros separados. El CTA sigue siendo opcional; una invitacion general no autoriza inventar un mecanismo de participacion. Estas orientaciones editoriales del proyecto no son una transcripcion de normativa oficial.'''


def title_is_brief_copy(data,title):
    if data.get('nombre'):
        return False
    from instrucciones_editoriales import output_leaks
    if output_leaks(data,dict(titulo=title)):return True
    return bool(re.search(r'^(?:una?\s+)?(?:pieza|evento)\s+para\b|[,;]\s*incluye\b|^(?:quiero|necesito)\b|^invitaci[oó]n\s+abierta\s+a\s+.+\s+a\s+una?\b', str(title or ''),re.I))


def event_context(data):
    """Contexto breve explicito: no deduce un nombre oficial del tema."""
    if data.get('es_evento') is not True:return ''
    value=str(data.get('informacion_adicional') or '').strip()
    match=re.fullmatch(r'(?:para|durante|en el marco de)\s+(?:la|el)\s+(.+)',value,re.I)
    return match[1] if match and len(match[1].split())<=8 else ''
