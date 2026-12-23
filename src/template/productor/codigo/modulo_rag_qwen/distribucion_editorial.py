"""Responsabilidades de los bloques de la pieza; no reglas para filtrar el dataset."""
import re
import unicodedata

def canonical(value):
    text=''.join(c for c in unicodedata.normalize('NFD',str(value or '').casefold()) if not unicodedata.combining(c))
    text=re.sub(r'(?<=\d)\s*([ap])\s*\.?\s*m\.?\b',r' \1m',text)
    return ' '.join(re.findall(r'\w+',text))

def placed_facts(data):
    return {k:data[k] for k in ('fecha','hora','lugar','dependencia') if data.get(k)}

def compact_optional_copy(data,content):
    """Quitar solo contenido ya expresado, sin inventar una redaccion nueva."""
    result=dict(content);changes=[]
    stop={'el','la','los','las','un','una','de','del','en','para','a','con','y','su','sus','se','que'}
    words=lambda text:set(canonical(text).split())-stop
    description=content.get('descripcion') or ''
    if description and not data.get('brief_editorial',{}).get('content_contract',{}).get('description_required'):
        known=words(content.get('titulo'))|words(data.get('fecha'))|words(data.get('hora'))|words(data.get('lugar'))
        filler={'informa','informar','comunica','comunicar','anuncia','anunciar'}
        if data.get('hora') and 'horario' in canonical(content.get('titulo')):filler.add('atencion')
        if words(description) and words(description)<=known|filler:
            result['descripcion']=None
            changes.append(dict(field='descripcion',original=description,reason='No agrega informacion a titulo y datos ya compuestos.'))
    subtitle=content.get('subtitulo') or ''
    if subtitle and canonical(subtitle)==canonical(content.get('titulo')):
        result['subtitulo']=None
        changes.append(dict(field='subtitulo',original=subtitle,reason='Repite exclusivamente el encabezado.'))
    cta=content.get('cta') or '';place=words(data.get('lugar'))
    if cta and place:
        # Solo una clausula locativa completa: todos sus terminos deben estar
        # presentes en el lugar confirmado. Canales de participacion se conservan.
        def location(match):
            clause=match.group(0)
            if 'sibu' not in canonical(clause) and words(clause) and words(clause)<=place:
                changes.append(dict(field='cta',original=clause,reason='Clausula locativa cubierta por Lugar.'))
                return ''
            return clause
        result['cta']=re.sub(r'\s+en\s+[^;.!?\n]+',location,cta,flags=re.I).strip()
    return result,changes

def distribution_issues(data,content):
    issues=[];title=canonical(content.get('titulo'))
    body=canonical(content.get('descripcion'));cta=canonical(content.get('cta'))
    if body and cta and len(cta.split())>=5 and (' '+cta+' ' in ' '+body+' ' or ' '+body+' ' in ' '+cta+' '):
        issues.append('cta: copia el cuerpo; expresar una accion breve distinta o null sin perder hechos confirmados.')
    for key in ('subtitulo','descripcion','cta'):
        value=canonical(content.get(key))
        if not value:continue
        # Nombrar el asunto dentro de una frase nueva es legítimo. Solo una
        # copia completa de la etiqueta equivale a no desarrollar el mensaje.
        if title and value==title:
            issues.append(key+': repite el titulo que ya encabeza la pieza.')
        for field,text in placed_facts(data).items():
            # No exigir borrar el sujeto del mensaje por coincidir con su dependencia.
            if field=='dependencia':continue
            # Canonizar signos y espacios permite 2:00 p. m. / 2:00 p.m.
            if canonical(text) in value:
                issues.append(key+': repite '+field+', ya disponible en su bloque propio.')
    return issues


def editorial_observations(data,content):
    """Orientaciones de estilo; nunca equivalen a errores factuales ni editan copia."""
    issues=distribution_issues(data,content)
    from desarrollo_editorial import development_issues,title_is_brief_copy
    issues.extend(development_issues(data,content))
    from calidad_redaccion import voice_notes,scope_alerts
    issues.extend(voice_notes(data,content))
    issues.extend(row['campo']+': '+row['motivo'] for row in scope_alerts(data,content))
    if title_is_brief_copy(data,content.get('titulo')):issues.append('titulo: convertir el encargo en un encabezado dirigido al lector.')
    from desarrollo_no_redundante import observations
    issues.extend(observations(data,content))
    contract=data.get('brief_editorial',{}).get('content_contract',{})
    for field,limit in (('subtitulo',contract.get('subtitle_max_chars',90)),
                        ('descripcion',contract.get('description_max_chars',180))):
        value=content.get(field) or ''
        if isinstance(value,str) and isinstance(limit,int) and len(value)>limit:
            issues.append(f'{field}: {len(value)} caracteres; orientacion {limit}. Comprobar legibilidad y ajuste real sin truncar.')
    return issues

def body_facts(data,fields):
    # Los valores completos permanecen en la solicitud, el auditor y el SVG.
    # El redactor del cuerpo no los necesita para volver a contarlos.
    excluded={'fecha','hora','lugar','dependencia','sede','nombre','solicitud_original'}
    facts={k:data[k] for k in fields if k not in excluded and data.get(k) not in (None,'',[])}
    reserved=list(placed_facts(data).values())+[data.get('nombre') or '']
    def scrub(value):
        if isinstance(value,list):return [scrub(item) for item in value]
        if not isinstance(value,str):return value
        for token in reserved:
            if not token:continue
            pattern=r'\s+'.join(re.escape(part) for part in str(token).split())
            value=re.sub(pattern,'',value,flags=re.I)
        value=' '.join(value.split()).strip(' ,;.')
        return re.sub(r'(?:\s+\b(?:al|a|en|el|la|de|del|con|para|y)\b)+$','',value,flags=re.I).strip()
    return {k:scrub(value) for k,value in facts.items()}
