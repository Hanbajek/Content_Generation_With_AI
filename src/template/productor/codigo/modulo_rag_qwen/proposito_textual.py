"""Propósito del pedido y límites de alcance, sin redactar contenido público."""
import re
from desarrollo_editorial import normalized

SOURCE_FIELDS=('tipo_pieza','tema','nombre','objetivo','accion_participacion',
               'publico_objetivo','informacion_adicional','informacion_pieza','solicitud_original')
FIELDS=('titulo','subtitulo','descripcion','cta','lema')


def source_text(data):
    # Excluir identidad, borradores y ejemplos recuperados: no confirman alcance.
    return normalized(' '.join(str(data.get(k) or '') for k in SOURCE_FIELDS))


def contract(data):
    source=source_text(data)
    intent=normalized(' '.join(str(data.get(k) or '') for k in ('tipo_pieza','objetivo','solicitud_original')))
    from intencion_afirmativa import mentions
    # Cada campo conserva sus limites; una prohibicion incidental no crea
    # una accion requerida ni niega otra accion afirmada en campo distinto.
    intentions=[normalized(str(data.get(k) or '')) for k in ('tipo_pieza','objetivo','solicitud_original')]
    registration=any(mentions(value,r'\binscri\w*\b') for value in intentions)
    call=any(mentions(value,r'\bconvocatoria\b') for value in intentions)
    closed=bool(re.search(r'\b(?:cerrad\w*|finalizad\w*|cancelad\w*|suspendid\w*)\b',intent))
    cinema=bool(re.search(r'\bcine\b',source))
    return dict(version='purpose-scope-v2-affirmative-mentions',
        requested_kind=data.get('tipo_pieza'),requested_topic=data.get('tema'),
        requested_purpose=data.get('objetivo') or data.get('solicitud_original'),
        communication_action='registration_notice' if registration else 'call_for_participation' if call else 'preserve_requested_purpose',
        closed_or_cancelled=closed,
        cinema_without_discussion=cinema and not re.search(r'\b(?:foro|cineforo|debate|analisis|discusion|conversatorio)\b',source+' '+normalized(data.get('concepto_visual'))),
        guidance='Comunicar la accion pedida, no solo mencionar su tema. No completar destinatarios, mecanismos ni requisitos ausentes. Subtitulo y CTA opcionales si no aportan; no repetir otro campo. La identidad solo confirma el nombre institucional.')


def purpose_issues(data,content):
    """Señales acotadas de sustitución del propósito; no mide atractivo."""
    policy=contract(data);source=source_text(data)
    text=normalized(' '.join(str(content.get(k) or '') for k in FIELDS))
    if policy['closed_or_cancelled']:return []
    issues=[]
    if policy['communication_action'] in ('registration_notice','call_for_participation'):
        has_action=bool(re.search(r'\b(?:inscri\w*|convocatoria|postula\w*|convocamos|convocad\w*|solicita\w*|participa\w*|sumate|unete)\b',text))
        displaced=re.search(r'\b(?:constru\w*|disen\w*|fortalec\w*|ampli\w*|desarroll\w*)\b.{0,65}\b(?:estrategias|mecanismos|recursos)\b',normalized(content.get('cta')))
        if not has_action or (displaced and not re.search(r'\b(?:estrategias|mecanismos|recursos)\b',source)):
            issues.append('descripcion: recuperar la convocatoria o inscripcion solicitada; el tema por si solo no comunica la accion y construir estrategias no equivale a solicitar apoyos.')
            if displaced:issues.append('cta: la accion cambia el proposito hacia construir estrategias no solicitadas; proponer una accion fiel o null.')
    return issues


def audience_alerts(data,content):
    """No convertir una identidad institucional en destinatarios confirmados.

    Solo destinatarios marcados por sintaxis; mencionar un colectivo en el tema
    o describirlo no basta para rechazarlo. El juicio semántico sigue vigente.
    """
    from contexto_historico import enabled
    if enabled(data):return []
    source=source_text(data);alerts=[]
    roles=(r'(?:(?:personal )?docente\w*|profesor(?:es|as|a|ado)?)',r'(?:personal )?administrativ\w*',r'egresad\w*',r'profesionales',r'pregrado',r'posgrado')
    for field in FIELDS:
        value=content.get(field) or '';plain=normalized(value)
        for role in roles:
            if re.search(r'\b'+role+r'\b',source):continue
            for match in re.finditer(r'\b'+role+r'\b',plain):
                prefix=plain[max(0,match.start()-100):match.start()]
                suffix=plain[match.end():match.end()+65]
                marked=re.search(r'\b(?:para|dirigid\w* a|destinad\w* a|bienestar de|benefici\w* a|convocad\w*|invit\w* a|convoca\w* a)\b',prefix)
                marked=marked or re.search(r'\b(?:pueden|podran|estan invitad\w*|estan convocad\w*)\b',suffix)
                if marked and not re.search(r'\b(?:no|sin)\b.{0,25}$',prefix):
                    alerts.append(dict(campo=field,texto=value,motivo='Destinatario adicional no confirmado: '+match.group()+'. La identidad institucional no confirma beneficiarios ni elegibilidad.'))
                    break
    return alerts


def requirement_alerts(data,content):
    """En avisos de solo tema, no inventar condiciones del proceso."""
    if contract(data)['communication_action']!='registration_notice':return []
    from calidad_redaccion import has_content_detail
    if has_content_detail(data):return []
    source=source_text(data);alerts=[]
    pattern=r'\b(?:requiere[n]?|se requiere|conlleva|bajo la supervision de|deben? (?:presentar|elaborar|realizar|tener))\b'
    if re.search(pattern,source):return []
    for field in FIELDS:
        value=content.get(field) or ''
        if re.search(pattern,normalized(value)):
            alerts.append(dict(campo=field,texto=value,motivo='Solo se anunciaron inscripciones: no se confirmaron condiciones, obligaciones ni supervision del proceso. Comunicar la convocatoria sin definir requisitos del programa.'))
    return alerts


GUIDANCE='''Conserva la accion comunicativa y el asunto actuales. Redacta una o dos frases completas para el lector, sin definir un programa supuesto ni describir la tarea editorial. Usa solamente los destinatarios, condiciones y mecanismos aportados. Subtitulo y CTA cumplen funciones distintas y pueden ser null si no añaden informacion. Puedes mencionar el asunto dentro de una frase nueva: no copies campos completos. Las instrucciones son criterios de escritura, no contenido que debas imprimir.'''
