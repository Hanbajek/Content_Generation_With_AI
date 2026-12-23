"""Controles acotados de copia: no escriben reemplazos ni certifican el tono."""
import re
from desarrollo_editorial import normalized,invitation_intent,needs_body

FIELDS=('subtitulo','descripcion','cta')
STOP=set('el la los las un una unos unas de del en para a con y o su sus se que al acerca sobre por es son lo les le como desde hasta este esta quiero queremos necesito hacer crear generar pieza grafica informando informar invitacion abierta invitar taller conferencia curso jornada encuentro comunidad estudiantil universidad estudiantes todos dirigida dirigido publico objetivo tema'.split())


def recognition_intent(data):
    purpose=normalized(data.get('objetivo'));kind=normalized(data.get('tipo_pieza'))
    explicit=purpose+' '+kind
    if re.search(r'\b(?:agradecer|agradecimiento|homenaje|homenajear)\b',explicit) and not re.search(r'\bno (?:agradecer|agradecimiento|homenajear)\b',explicit):return True
    if re.search(r'\bconmemorativ\w*\b',kind) and re.search(r'\breconocer\b',purpose) and re.search(r'\b(?:labor|trabajo|esfuerzo|dedicacion|trayectoria)\b',purpose):return True
    return False


def brief_recognition(data):
    if not recognition_intent(data):return False
    values={normalized(data.get(k)) for k in ('tema','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','actividades') if data.get(k)}
    return sum(map(len,values))<=300


RECOGNITION_SYSTEM='''Redacta un reconocimiento universitario para quien lo leerá. El cuerpo debe expresar agradecimiento directo por la labor indicada, con una o dos frases naturales, cálidas y sobrias.
No describas para qué sirve la pieza, el espacio o el mensaje. No escribas que se busca destacar, honrar o reconocer: realiza ese reconocimiento con tus palabras. No anuncies un evento, premio ni actividad. Evita promesas, consignas comerciales y párrafos repetidos.
Devuelve sólo JSON con los campos editables indicados; si no hay lista, devuelve titulo, subtitulo, descripcion y cta. Conserva los campos bloqueados. Título: nombra el asunto; subtítulo y CTA pueden ser null cuando no aporten. Descripción: mensaje final de agradecimiento, no una explicación del encargo. Conserva los hechos proporcionados y no inventes nombres, fechas, logros ni condiciones. Las referencias orientan la voz, no añaden hechos actuales.'''


def voice_system(data):
    if recognition_intent(data):return RECOGNITION_SYSTEM
    from proposito_textual import contract
    if contract(data)['communication_action']=='call_for_participation':return CALL_SYSTEM
    return REGISTRATION_SYSTEM if registration_notice(data) else VOICE_SYSTEM


def registration_notice(data):
    kind=normalized(data.get('tipo_pieza'));purpose=normalized(data.get('objetivo') or data.get('tema'))
    return bool(re.search(r'\b(?:anuncio|aviso|convocatoria|informativ\w*)\b',kind) and re.search(r'\b(?:inscrip\w*|convocatoria)\b',purpose+' '+kind) and not re.search(r'\b(?:no|sin|cerrad\w*|finalizad\w*|cancelad\w*)\b',purpose))


REGISTRATION_SYSTEM='''Redacta un anuncio universitario de inscripción desde los datos proporcionados. Comunica el anuncio directamente a su público; no expliques lo que busca la pieza. Devuelve sólo JSON con los campos editables indicados, o titulo, subtitulo, descripcion y cta si no hay lista.
El cuerpo comunica el proceso anunciado, con una o dos frases naturales. Incluye destinatarios solo cuando se aportaron. Puedes expresar una invitación cercana sin prometer resultados. No deduzcas características del público, requisitos, beneficios o procedimientos a partir de lo habitual en ese programa. Conserva sólo los datos aportados y la identidad institucional configurada.
Título: asunto concreto. Subtítulo: enfoque o público confirmado, sin restringirlo. CTA: invitación breve a participar o inscribirse, opcional si no añade algo distinto; si la acción ya está en el cuerpo, usa null. Nunca copies el cuerpo en el CTA. No inventes canal, oficina, guía, enlace, cupos, gratuidad ni fechas. Los datos ausentes permanecen pendientes. Fecha, lugar y dependencia se componen aparte. Conserva los textos bloqueados y los mecanismos confirmados. Usa voz cercana, sobria y clara, con frases completas y sin repetir párrafos.'''


def has_content_detail(data):
    """Reconocer el caso de sólo tema; ante detalles nuevos no inferir su alcance."""
    if data.get('actividades') or data.get('contenido_referencia') or data.get('datos_historicos'):return True
    labels=' '.join(str(data.get(k) or '') for k in ('tema','tipo_pieza','nombre','publico_objetivo'))
    known=set(normalized(labels).split())|STOP
    values=[str(data.get(k) or '') for k in ('objetivo','informacion_adicional','informacion_pieza','solicitud_original')]
    for value in values:
        for key in ('fecha','hora','lugar','dependencia','sede'):
            if data.get(key):value=value.replace(str(data[key]),'')
        if {w for w in normalized(value).split() if w.isalpha()}-known:return True
    return False


def scope_alerts(data,content):
    """No confirmar temario/modalidad/público novel sólo por ser plausibles.

    La guarda de temario se limita a pedidos sin detalle de contenido. Una
    descripción concreta aportada por el usuario sigue en auditoría semántica.
    """
    if not invitation_intent(data):return []
    source=normalized(' '.join(str(data.get(k) or '') for k in ('tema','nombre','tipo_pieza','objetivo','publico_objetivo','informacion_adicional','informacion_pieza','solicitud_original')))
    alerts=[]
    for field in FIELDS:
        value=content.get(field) or '';plain=normalized(value)
        from proposito_textual import contract
        if contract(data)['cinema_without_discussion'] and re.search(r'\b(?:analisis critico|cineforo|sesion de debate)\b',plain) and not re.search(r'\b(?:sin|no)\b',plain):
            alerts.append(dict(campo=field,texto=value,motivo='La invitacion al cine no confirma una actividad de analisis critico, cineforo o debate; conservar el tipo de experiencia solicitado.'))
        if contract(data)['cinema_without_discussion'] and not re.search(r'\b(?:pelicul\w*|films?|ciclo|programacion)\b',source) and re.search(r'\b(?:(?:seleccion|ciclo) de peliculas|peliculas (?:que|sobre))\b',plain):
            alerts.append(dict(campo=field,texto=value,motivo='Solo se pidio una invitacion al cine, no una seleccion ni un ciclo de peliculas con contenido especifico. Redactar la invitacion sin inventar la programacion.'))
        novel=re.search(r'\b(?:para|dirigido a) (?:los |las )?(?:principiantes|iniciantes|expertos|especialistas)\b',plain)
        negated=lambda match: bool(match and re.search(r'\b(?:no|sin)\b(?:\s+\w+){0,5}\s*$',plain[:match.start()]))
        if novel and not negated(novel) and not any(w in source.split() for w in ('principiantes','iniciantes','expertos','especialistas')):
            alerts.append(dict(campo=field,texto=value,motivo='Nivel o público especializado no confirmado; conservar el alcance aportado.'))
        if has_content_detail(data):continue
        # Marcadores de programa ofrecido, no palabras sueltas de la disciplina.
        marker=r'\b(?:se (?:abordaran?|tratara[n]?|ensenara[n]?|trabajara[n]?|ofrecera[n]?)|abordando|aprenderas|aprenderan|ensenaremos|incluira|incluira[n]|esta disenado para)\b'
        announced=re.search(marker,plain)
        added=set(plain[announced.end():].split())-set(source.split())-STOP if announced else set()
        method=re.search(r'\b(?:a traves de (?:practicas|ejercicios)|enfoque practico)\b',plain)
        unsupported_method=method and not negated(method) and not re.search(r'\b(?:practic\w*|ejercicios)\b',source)
        if (announced and not negated(announced) and added) or unsupported_method:
            alerts.append(dict(campo=field,texto=value,motivo='Sólo se confirmó el tema, no un temario, metodología ni resultados de aprendizaje. Redactar una invitación general sin afirmar qué se enseñará.'))
    return alerts


def repeated_words(data,content):
    issues=[];name=normalized(data.get('nombre'))
    for field in FIELDS:
        text=str(content.get(field) or '')
        tokens=list(re.finditer(r'\b\w+\b',text))
        for first,second in zip(tokens,tokens[1:]):
            before,after=normalized(first.group()),normalized(second.group())
            # No confundir listas como C, C++ o etiquetas separadas por signos
            # con una palabra repetida accidentalmente dentro de una oración.
            adjacent=text[first.end():second.start()].isspace()
            if adjacent and before.isalpha() and before==after and before not in ('muy','mas','no','si') and before+' '+after not in name:
                issues.append(field+': repetición inmediata de la palabra «'+before+'»; reescribir sin recortar ni cambiar datos.')
                break
    return issues


def voice_notes(data,content):
    from proposito_textual import purpose_issues
    issues=repeated_words(data,content)+duplicate_body_cta(data,content)+cross_field_duplicates(data,content)+near_duplicate_optional_fields(data,content)+punctuation_issues(data,content)+purpose_issues(data,content)
    cta=normalized(content.get('cta'))
    if re.search(r'\b(?:transformar|cambiar|revolucionar)(?:a)? (?:tu|su) (?:vision|vida|futuro|mundo)\b',cta):
        issues.append('cta: sustituir la promesa publicitaria vaga por una acción breve relacionada con la invitación, o null si ya está comunicada.')
    if needs_body(data) and invitation_intent(data) and content.get('descripcion') and not content.get('subtitulo') and not content.get('cta'):
        issues.append('subtitulo: valorar un enfoque complementario y un CTA útil; no dejarlos vacíos sólo porque el usuario no los redactó. Null sigue siendo válido si duplican el cuerpo.')
    return issues


BODY_CTA_PREFIX_NOTE='descripcion: comienza repitiendo el CTA; desarrollar el proposito confirmado como una frase para el lector, conservando los datos y dejando la accion breve en su campo. No limitarse a cambiar el verbo o retirar la frase inicial.'


def duplicate_body_cta(data,content):
    body=normalized(content.get('descripcion')).strip(' ¡!¿?.,:;')
    cta=normalized(content.get('cta')).strip(' ¡!¿?.,:;')
    # Una accion breve puede repetir el inicio del cuerpo aunque no alcance
    # cinco palabras. Pedir otra redaccion del cuerpo; no borrar el CTA ni
    # tocar los datos que lo acompanan. Es una observacion, no un veto factual.
    quoted=str(content.get('descripcion') or '').lstrip().startswith(('"',"'",'«','“'))
    if (body and cta and len(cta.split())>=3 and not quoted
            and needs_body(data)
            and (body==cta or body.startswith(cta+' '))):
        return [BODY_CTA_PREFIX_NOTE]
    if body and body==cta and len(body.split())>=4:
        return ['cta: copia exactamente el cuerpo; conservar el mensaje en una sola función y proponer una acción distinta o null.']
    return []


def cross_field_duplicates(data,content):
    """Solo igualdad completa; un subtitulo complementario nunca se elimina."""
    seen={};issues=[]
    for field in ('titulo','subtitulo','descripcion','cta','lema'):
        value=normalized(content.get(field))
        if not value:continue
        previous=seen.get(value)
        if previous and not (previous=='descripcion' and field=='cta'):
            issues.append(field+': duplica exactamente '+previous+'; redactar un complemento distinto o null si este campo es opcional.')
        seen.setdefault(value,field)
    return issues


def punctuation_issues(data,content):
    issues=[]
    for field in ('titulo','subtitulo','descripcion','cta','lema'):
        value=content.get(field) or ''
        if field=='titulo' and data.get('nombre') and value==data['nombre']:continue
        for opening,closing in (('¡','!'),('¿','?')):
            if opening in value and value.count(opening)>value.count(closing):
                issues.append(field+': signo '+opening+' sin cierre; completar la frase con puntuacion coherente sin cambiar datos.')
    return issues


def explicit_optional(data,field):
    label={'subtitulo':r'subtitulos?','cta':r'cta','lema':r'lemas?'}[field]
    return bool(data.get(field) or data.get('brief_editorial',{}).get('content_contract',{}).get(field+'_required') or re.search(r'\b'+label+r'\b',normalized(data.get('solicitud_original'))))


def deduplicate_optional(data,content,editable=None):
    """Igualdad completa, sin reescribir frases ni eliminar datos únicos.

    Solo copia generada y campos opcionales no prescritos. Mantener siempre
    titulo y cuerpo; una repetición exacta no necesita otra inferencia.
    """
    result=dict(content);seen={};changes=[]
    def key(value):return ' '.join(str(value or '').casefold().split())
    for field in ('titulo','descripcion','subtitulo','cta','lema'):
        text=key(result.get(field))
        if not text:continue
        if text in seen and field in ('subtitulo','cta','lema') and (editable is None or field in editable) and not explicit_optional(data,field):
            changes.append(dict(field=field,original=result[field],retained_in=seen[text],reason='Repeticion exacta completa en un campo opcional; no se pierde informacion.'))
            result[field]=None
        else:seen.setdefault(text,field)
    # Otra forma verificable: una invitación completa al mismo asunto ya
    # expresada en el cuerpo. No usar similitud ni bolsas de palabras para borrar.
    from proposito_textual import contract
    policy=contract(data);body=normalized(result.get('descripcion'));topic=normalized(data.get('tema'))
    if policy['communication_action']=='call_for_participation' and not policy['closed_or_cancelled'] and topic and ' '+topic+' ' in ' '+body+' ' and not re.search(r'\b(?:no|sin|cancelad\w*|suspendid\w*)\b',body) and re.search(r'\b(?:invita(?:mos)? a participar|solicita(?:mos)? la participacion|participa(?:r)? en)\b',body):
        from contexto_institucional import context
        identity=context(data)
        names=[normalized(identity.get(k)) for k in ('institucion','nombre_corto','sigla') if identity.get(k)]
        actor=r'(?:(?:la )?(?:'+'|'.join(re.escape(name) for name in names)+r') )?' if names else ''
        generic=actor+r'(?:(?:te )?invita(?:mos)? a )?participa(?:r|cion)? (?:en |a )?(?:la )?convocatoria (?:de |para )?'+re.escape(topic)
        for field in ('subtitulo','cta'):
            value=result.get(field)
            if value and (editable is None or field in editable) and not explicit_optional(data,field) and re.fullmatch(generic,normalized(value)):
                changes.append(dict(field=field,original=value,retained_in='descripcion',reason='Invitacion general completa al mismo asunto; el cuerpo ya comunica esa accion. Sin datos ni condiciones adicionales.'))
                result[field]=None
    return result,dict(version='bounded-optional-dedup-v2',changes=changes,manual_edit=False)


def near_duplicate_optional_fields(data,content):
    """Alerta léxica conservadora para pedir revisión, nunca borrar paráfrasis."""
    stop=set('el la los las un una unos unas de del en para a con y o su sus se que al por es son le les invita invitamos solicita'.split())
    def terms(value):
        return {('participar' if word.startswith('particip') else word) for word in normalized(value).split() if word not in stop}
    body=terms(content.get('descripcion'));issues=[]
    for field in ('subtitulo','cta'):
        words=terms(content.get(field))
        if len(words)>=4 and words<=body and not explicit_optional(data,field):
            issues.append(field+': repite el mismo contenido del cuerpo con variaciones menores; aportar un complemento o accion distinta, o null si no añade informacion.')
    return issues


CALL_SYSTEM='''Redacta una convocatoria universitaria para el lector desde el asunto confirmado. Devuelve solo JSON con los campos editables indicados, o titulo, subtitulo, descripcion y cta si no hay lista. El titulo identifica la convocatoria y su asunto; el cuerpo comunica la invitacion en una o dos frases. Conserva el proposito actual sin sustituirlo por otra actividad. No inventes beneficiarios, mecanismos de inscripcion, requisitos, servicios ni garantias. Un subtitulo complementa; puede ser null. El CTA puede invitar a participar en la convocatoria sin anunciar registros ni canales nuevos; puede ser null si ya se comunica la accion. No repitas la misma frase en distintos campos. Usa voz clara, sobria y cercana. Conserva todos los datos confirmados y los campos bloqueados.'''


VOICE_SYSTEM='''Redacta para el lector de una pieza universitaria con voz cercana, clara y sobria. Devuelve sólo JSON con los campos editables indicados. Conserva los campos bloqueados y todos los datos confirmados. No redactes objetivos para el diseñador.
Respeta la finalidad del pedido: un reconocimiento expresa gratitud, un aviso comunica información y una invitación invita. No conviertas todas las piezas en eventos ni en llamados a participar. Si sólo conoces el tema de una invitación, formula una invitación o pregunta pertinente que permita acercarse a ese tema. No definas la disciplina ni anuncies lo que se enseñará. La invitación debe poder publicarse aunque todavía no se conozca el programa. Puedes ser creativo en la formulación; no inventes temario, metodología, resultados, nivel del público ni condiciones de participación.
descripcion: una o dos frases naturales dirigidas al lector, sin enumerar supuestos contenidos ni prometer beneficios. Evita palabras repetidas y frases de publicidad comercial.
subtitulo: propone una idea breve de enfoque o destinatarios confirmados que aporte algo diferente del título y el cuerpo. Puede ser null si no aporta. Conserva un subtítulo útil existente.
cta: una acción breve pertinente a la invitación. Una invitación general a participar es válida sin inscripción. No añadas mecanismos ni enlaces. Puede ser null si la acción ya se comunica en el cuerpo; no copies una oración larga del cuerpo para rellenarlo.
Fecha, hora, lugar y dependencia se imprimen aparte: no inventarlos ni repetirlos. El nombre confirmado no se cambia. Las referencias de estilo orientan la voz, nunca confirman hechos de esta pieza. No expliques estos criterios en la salida.'''
