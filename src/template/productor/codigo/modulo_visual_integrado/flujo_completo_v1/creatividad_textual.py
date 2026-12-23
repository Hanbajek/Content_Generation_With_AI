"""Excepciones factuales limitadas a saludos y llamados generales completos.

No modifica redacción ni puntúa tono. Una frase con condiciones adicionales
no encaja en estas expresiones completas y sigue en revisión semántica.
"""
import re
from desarrollo_editorial import normalized,invitation_intent


def safe_general_invitation(data,text):
    sentences=[normalized(s) for s in re.split(r'[.!?;]+',str(text or '')) if normalized(s)]
    if not sentences:return False
    topic=normalized(data.get('tema'))
    topics={topic}
    for key in ('tema','nombre'):
        value=normalized(data.get(key))
        value=re.sub(r'^(?:invitacion (?:a|al|a la) |encuentro de |jornada de )','',value)
        if value:topics.add(value)
    if topic=='ia':topics.add('inteligencia artificial')
    source=normalized(' '.join(str(data.get(k) or '') for k in ('tipo_pieza','tema','solicitud_original')))
    if re.search(r'\b(?:no|sin|cancelad[oa]|suspendid[oa])\b',source):return False
    from auditoria_editorial import positive_registration
    registration_source=' '.join(str(data.get(k) or '') for k in ('tipo_pieza','tema','objetivo','accion_participacion','informacion_adicional','informacion_pieza'))
    can_register=positive_registration(registration_source) and not re.search(r'\b(?:cerrad\w*|finalizad\w*|pasad\w*|cancelad\w*)\b',normalized(registration_source))
    activities={w for w in ('conferencia','taller','encuentro','jornada') if re.search(r'\b'+w+r'\b',source)}
    for sentence in sentences:
        if sentence in ('hola','te esperamos'):continue
        if can_register and re.fullmatch(r'(?:participa(?:r)? en el proceso de inscripcion|participa en la inscripcion|inscribete)',sentence):continue
        if not invitation_intent(data) and data.get('es_evento') is not True:return False
        if sentence in ('participa','ven y participa','sumate','acompananos'):continue
        match=re.fullmatch(r'(?:ven a disfrutar|te gustaria disfrutar|te gustaria ver|quieres ver) (?:de |del |el |la |una? )?(.+)',sentence)
        if match and (match[1] in topics or (match[1]=='pelicula' and 'cine' in topics)):continue
        match=re.fullmatch(r'quieres (?:conocer|saber|explorar)(?: mas)? sobre (.+)',sentence)
        if match and re.sub(r'^(?:el|la) ','',match[1]) in topics:continue
        match=re.fullmatch(r'(?:ven|asiste|participa) (?:a|en) (?:el|la|nuestro|nuestra) (\w+)',sentence)
        if match and match[1] in activities:continue
        return False
    return True


def check_consistency(evaluation):
    """Una razon contradictoria exige repetir el juicio, nunca aprobarlo a ciegas."""
    reason=normalized(evaluation.get('motivo'))
    if evaluation.get('estado')=='no_respaldado' and 'no afirma un hecho externo' in reason and not re.search(r'\b(?:pero|aunque|sin embargo)\b',reason):
        raise ValueError('Juicio contradictorio: marca no_respaldado pero el motivo dice que no afirma un hecho externo. Identificar el hecho añadido o clasificar como creativo; no reescribir el texto.')


def reconcile(data,text,evaluation):
    if evaluation.get('estado')=='no_respaldado' and safe_general_invitation(data,text):
        return {**evaluation,'original_model_evaluation':dict(evaluation),'estado':'creativo','evidencia_ids':[],
            'motivo':'Saludo o invitación general completa al asunto confirmado; no afirma logística, programa ni condiciones.',
            'deterministic_basis':'bounded_general_invitation_v1'}
    check_consistency(evaluation)
    return evaluation
