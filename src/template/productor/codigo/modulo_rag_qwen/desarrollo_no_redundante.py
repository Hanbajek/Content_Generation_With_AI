"""Plan de funciones de texto. Orientación del proyecto, sin editar la salida del modelo."""
import copy
import json
import re
import unicodedata

VERSION = 'desarrollo_editorial_v3'
GUIDANCE = '''Distribuye el mensaje por función antes de escribir, sin imprimir tu planificación.
El título identifica el asunto y conserva completo el nombre confirmado. El cuerpo aporta el propósito, la información o el reconocimiento: no vuelvas a usar el título como primera oración ni repitas una idea primero como pregunta y después como invitación. Mencionar el tema cuando es necesario no es repetir por sí solo.
Desarrolla el contenido confirmado con una o dos frases naturales; evita que una convocatoria sea sólo una cadena de exclamaciones o que el cuerpo explique el encargo. No agregues beneficios, actividades, servicios o condiciones para alargarlo. Si sólo hay un aviso de horario ya compuesto aparte, no rellenes el cuerpo por obligación.
Un subtítulo que precisa público, enfoque o información distinta se conserva separado. El CTA es opcional: si hay una acción o mecanismo confirmado, comunícalo una sola vez sin repetir el título ni el cuerpo. Un agradecimiento o una pieza informativa no necesita convertirse en convocatoria.
La fecha, la hora, el lugar y la dependencia tienen sus bloques; la dependencia no se incorpora a la prosa. Conserva los hechos y los detalles sustantivos en el conjunto. Revisa el español y evita palabras accidentales de otro idioma, sin cambiar nombres propios ni canales confirmados.
Estas son pautas editoriales del proyecto, no una nueva norma institucional. En una revisión edita exclusivamente los campos autorizados y conserva intactos los bloqueados. No borres ni recortes automáticamente un texto por parecerse a otro.'''


def enabled(data):
    return data.get(VERSION, True) is True


def observations(data, content):
    """Señales concretas para una única revisión; no rechazan el flyer ni editan texto."""
    if not enabled(data):return []
    from distribucion_editorial import canonical
    from cobertura_contenido import is_editorial_purpose_copy
    issues=[];body=content.get('descripcion') or '';plain=canonical(body)
    purpose=canonical(data.get('objetivo'));topic=canonical(data.get('tema'))
    if plain and plain==purpose and re.match(r'^(?:explorar|compartir|intercambiar|agradecer|reconocer|informar|recordar)\b',plain):
        issues.append('descripcion: desarrolla el propósito confirmado como mensaje al lector, sin copiar solamente su infinitivo.')
    sentences=[canonical(s) for s in re.split(r'[.!?\n]+',body) if len(canonical(s).split())>=4]
    if len(sentences)!=len(set(sentences)):
        issues.append('descripcion: repite una oración completa; expresar cada idea una sola vez conservando los hechos.')
    if len(topic.split())>=3 and plain.count(topic)>=3:
        issues.append('descripcion: repite el mismo asunto tres veces; desarrollar su propósito en lugar de encadenar invitaciones equivalentes.')
    if not body and not content.get('subtitulo') and data.get('informacion_pieza') and not is_editorial_purpose_copy(data,'informacion_pieza'):
        detail=canonical(data['informacion_pieza']);shown=canonical(' '.join(content.get(k) or '' for k in ('titulo','cta')))
        if detail and detail not in shown:
            issues.append('descripcion: falta la información confirmada que no comunican los otros campos; desarrollarla sin añadir hechos.')
    return issues


def plan(data):
    kind=''.join(c for c in unicodedata.normalize('NFD',str(data.get('tipo_pieza','')).casefold()) if not unicodedata.combining(c))
    if 'reconocimiento' in kind or 'agradecimiento' in kind:
        purpose='Expresar gratitud o reconocimiento por la participación confirmada; no anunciar un nuevo evento.'
    elif 'informativ' in kind:
        purpose='Comunicar la información aportada y su sentido para el lector, sin presentar una nueva norma o servicio.'
    elif 'aviso' in kind:
        purpose='Comunicar el cambio o dato confirmado; el cuerpo puede ser breve o innecesario si todos los datos ya van en otros bloques.'
    else:
        purpose='Desarrollar el propósito confirmado y lo que se invita a compartir o realizar, sin prometer resultados.'
    return dict(version=VERSION, funcion_cuerpo=purpose,
                nombre_confirmado=data.get('nombre') or None,
                proposito_confirmado=data.get('objetivo') or None,
                informacion_confirmada=data.get('informacion_pieza') or None,
                accion_confirmada=data.get('accion_participacion') or None,
                logistica_en_otros_bloques=[k for k in ('fecha','hora','lugar','dependencia') if data.get(k)],
                subtitulo_complementario_se_conserva=True, cta_obligatorio=False,
                reescribir_datos=False, agregar_hechos=False, imponer_longitud_minima=False)


def apply(data, payload, system):
    # La comparación de primeras salidas no justificó activarlo por defecto.
    # La mejora normal utiliza las revisiones localizadas y sus campos bloqueados.
    if data.get('plan_primer_borrador_v3') is not True or not enabled(data):return system
    payload['instruccion_distribucion_del_mensaje']=plan(data)
    return system+'\n'+GUIDANCE


def local_messages(data, messages):
    if not enabled(data):return messages
    result=copy.deepcopy(messages)
    payload=json.loads(result[-1]['content'])
    result[0]['content']+='\nEscribe únicamente el texto final que leerá el público, sin describir la edición, los campos, las comprobaciones ni el proyecto. Cada idea debe aportar información distinta. Conserva los hechos y el alcance de los campos bloqueados; no añadas objetivos o beneficios para desarrollar el cuerpo.'
    result[-1]['content']=json.dumps(payload,ensure_ascii=False)
    return result
