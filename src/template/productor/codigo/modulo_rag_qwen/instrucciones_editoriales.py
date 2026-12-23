"""Separar instrucciones explícitas al modelo sin reescribir datos ni borradores."""
import re
import unicodedata


def normalized(value):
    return ' '.join(re.findall(r'\w+',''.join(c for c in unicodedata.normalize('NFD',str(value or '').casefold()) if not unicodedata.combining(c))))


def instruction_sentence(value):
    text=str(value or '').strip()
    # Una cita completa puede ser contenido de una pieza, no un encargo.
    if (text.startswith('«') and text.rstrip('.!?').endswith('»')):return False
    text=normalized(text)
    writing=re.search(r'\b(?:titulo|subtitulo|cuerpo|descripcion|mensaje|redaccion|texto|textos)\b',text)
    anatomy=re.search(r'\bcuerpo humano\b',text) and not re.search(r'\b(?:texto|descripcion|redaccion|mensaje)\b',text)
    return bool(writing and not anatomy and re.match(r'^(?:(?:quiero|necesito|solicito|prefiero) que|que) (?:el modelo|el asistente|la ia) (?:no )?(?:proponga|redacte|genere|escriba|elabore|disene|produzca)\b',text))


def split_instructions(value,protected=()):
    if not isinstance(value,str):return value,[]
    kept=[];instructions=[]
    names={normalized(n) for n in protected if n}
    for sentence in re.split(r'(?<=[.!?;])\s+|\n+',value):
        if normalized(sentence) not in names and instruction_sentence(sentence):instructions.append(sentence.strip())
        else:kept.append(sentence)
    return (' '.join(kept).strip() if instructions else value),instructions


def route_instructions(data):
    """Mutar sólo campos descriptivos, conservando origen y solicitud íntegra."""
    from desarrollo_editorial import normalized
    # Un tema duplicado no es información adicional para imprimir aparte.
    for key in ('informacion_pieza','informacion_adicional'):
        value=data.get(key)
        if not isinstance(value,str) or not value.strip() or value==data.get('nombre'):continue
        plain=normalized(value).strip(' .')
        theme=normalized(data.get('tema'))
        stripped=re.sub(r'^(?:una? )?pieza (?:para|sobre|de|que comunique)\s+','',plain)
        without_article=lambda s: re.sub(r'^una?\s+','',s)
        if theme and (plain==theme or without_article(stripped)==without_article(theme)):
            data.setdefault('input_routing',[]).append(dict(source_field=key,original=value,destination='intencion_comunicativa',reason='Etiqueta del encargo, no un dato adicional para publicar.'))
            data[key]=''
    for field in ('informacion_adicional','informacion_pieza','objetivo','accion_participacion'):
        original=data.get(field)
        retained,instructions=split_instructions(original,protected=[data.get('nombre')])
        if not instructions:continue
        data[field]=retained
        preferences=data.setdefault('editorial_instructions',[])
        for item in instructions:
            if item not in preferences:preferences.append(item)
        data.setdefault('input_routing',[]).append(dict(source_field=field,original=original,
            destination='editorial_instructions',retained=retained,reason='Instrucción explícita de redacción; no es un hecho ni texto para publicar.'))
    return data


def requested_body(data):
    return any(re.search(r'\b(?:proponga|redacte|genere|escriba|elabore)\b.*\b(?:cuerpo|descripcion|mensaje de agradecimiento)\b',normalized(item))
        and not re.search(r'\b(?:el modelo|el asistente|la ia) no\b',normalized(item)) for item in data.get('editorial_instructions',[]))


def output_leaks(data,content):
    issues=[];names=[data.get('nombre')]
    for field in ('titulo','subtitulo','descripcion','cta','lema'):
        _,instructions=split_instructions(content.get(field),protected=names)
        if instructions:issues.append(field+': imprime una instrucción al modelo; redactar un mensaje para el público, sin copiar el encargo.')
        value=content.get(field)
        if not isinstance(value,str) or normalized(value) in {normalized(n) for n in names if n}:continue
        source=normalized(' '.join(str(data.get(k) or '') for k in ('solicitud_original','tema','nombre','objetivo','informacion_pieza','informacion_adicional')))
        for phrase in ('presupuesto breve','presupuesto_breve','datos_actuales','description_max_chars','campos_editables'):
            if phrase in normalized(value) and phrase not in source:
                issues.append(field+': imprime un control interno; comunicar la actividad al lector.')
                break
        process=r'^(?:(?:esta|la) pieza(?: (?:grafica|conmemorativa|informativa|universitaria))?|(?:este|el) (?:flyer|afiche|anuncio)) (?:busca|pretende|invita a|tiene como objetivo|esta disenad[oa] para)\b'
        if any(re.search(process,normalized(sentence)) for sentence in re.split(r'(?<=[.!?;])\s+|\n+',value)):
            issues.append(field+': explica lo que busca la pieza; expresar directamente el reconocimiento, aviso o invitación para el lector.')
    return issues
