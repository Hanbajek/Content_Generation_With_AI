"""Contrato de entrada guiada. No redacta ni sustituye la salida del modelo."""
import calendar,copy,re
from visual_policy import resolve as resolve_visual
from datetime import datetime

class BriefError(ValueError):
    def __init__(self,errors):
        self.errors=errors
        super().__init__(' '.join(errors.values()))

ENUMS={
 'kind':('auto','invitacion','convocatoria','aviso','conmemoracion','informativa'),
 'subtitle':('auto','include','omit'),'body':('auto','include','omit'),
 'cta':('auto','include','omit'),'slogan':('auto','include','omit'),
 'length':('auto','short'),'style':('auto','photograph','illustration','collage'),
 'scenes':('auto','integrated','collage','single','multiple'),'mood':('auto','vibrant','restrained'),
 'phase':('auto','lugar','etapa')}
FIELDS=('prompt','audience','purpose','fixed_title','date_start','date_end','place','dependency','activities','requirements','action','visual_notes')
MONTHS={'enero':1,'febrero':2,'marzo':3,'abril':4,'mayo':5,'junio':6,'julio':7,'agosto':8,'septiembre':9,'setiembre':9,'octubre':10,'noviembre':11,'diciembre':12}
LABELS={'kind':'Tipo de pieza','audience':'Público','purpose':'Objetivo','fixed_title':'Título confirmado','date_start':'Fecha inicial','date_end':'Fecha final','place':'Lugar','dependency':'Dependencia','activities':'Actividades','requirements':'Requisitos o información adicional','action':'Cómo participar','visual_notes':'Preferencias visuales'}

def parse_date(value):
    value=value.strip().lower()
    if not value:return None
    match=re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})',value)
    if match:year,month,day=map(int,match.groups())
    else:
        match=re.fullmatch(r'(\d{1,2})\s+(?:de\s+)?([a-z]+)(?:\s+(?:de\s+)?(\d{4}))?',value)
        if not match:return None
        day=int(match[1]);month=MONTHS.get(match[2]);year=int(match[3]) if match[3] else None
        if month is None:return None
    if year is not None and not 1<=year<=9999:raise ValueError('El año no es válido.')
    if not 1<=month<=12 or not 1<=day<=calendar.monthrange(year or 2000,month)[1]:raise ValueError('Esa fecha no existe. Revisa el día y el mes.')
    return year,month,day

def compile_brief(raw):
    if not isinstance(raw,dict):raise BriefError({'form':'La solicitud debe ser un objeto.'})
    data={k:str(raw.get(k,'')).strip() for k in FIELDS}
    errors={}
    if len(data['prompt'])<5:errors['prompt']='Cuéntanos qué debe comunicar la pieza (al menos 5 caracteres).'
    for key,value in data.items():
        if len(value)>6000:errors[key]='Este campo supera los 6000 caracteres.'
    for key,options in ENUMS.items():
        data[key]=raw.get(key,'auto')
        if data[key] not in options:errors[key]='Selecciona una opción válida.'
    quantity=raw.get('quantity',1)
    if isinstance(quantity,bool) or not isinstance(quantity,int) or not 1<=quantity<=3:errors['quantity']='Puedes pedir de 1 a 3 piezas.'
    data['quantity']=quantity
    schedules=raw.get('schedules',[])
    data['schedules']=[]
    if not isinstance(schedules,list) or len(schedules)>6:errors['schedules']='Añade hasta seis franjas horarias.'
    else:
        for i,slot in enumerate(schedules):
            if not isinstance(slot,dict):errors['schedules']='Revisa las franjas horarias.';break
            start=str(slot.get('start','')).strip();end=str(slot.get('end','')).strip()
            if not start and not end:continue
            if not start:errors['schedules']='Indica la hora inicial de cada franja.'
            if any(v and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v) for v in (start,end)):errors['schedules']='Revisa las horas indicadas.'
            elif end and start and end<=start:errors['schedules']='La hora final debe ser posterior a la inicial. Para una jornada nocturna, acláralo en la idea.'
            data['schedules'].append(dict(start=start,end=end))
    dates={}
    warnings=[]
    for key in ('date_start','date_end'):
        try:dates[key]=parse_date(data[key])
        except ValueError as exc:errors[key]=str(exc)
        if data[key] and key not in errors and dates.get(key) is None:warnings.append('La fecha «'+data[key]+'» se conserva como la escribiste; el modelo deberá interpretarla.')
    a,b=dates.get('date_start'),dates.get('date_end')
    if data['date_end'] and not data['date_start']:errors['date_start']='Indica la fecha inicial o deja ambas fechas vacías.'
    if a and b and a[0] is not None and b[0] is not None and b<a:errors['date_end']='La fecha final es anterior a la inicial.'
    if a and b and a[0] is None and b[0] is None and b[1:]<a[1:]:warnings.append('El intervalo parece cruzar de año. Confirma ese detalle en tu idea; no se asignará un año automáticamente.')
    if errors:raise BriefError(errors)
    facts={}
    mapping={'audience':'publico_objetivo','purpose':'objetivo','fixed_title':'nombre','place':'lugar','dependency':'dependencia','requirements':'informacion_adicional','action':'accion_participacion'}
    for src,dst in mapping.items():
        if data[src]:facts[dst]=data[src]
    if data['kind']!='auto':facts['tipo_pieza']=data['kind']
    if data['date_start']:facts['fecha']=('del '+data['date_start']+' al '+data['date_end']) if data['date_end'] else data['date_start']
    if data['schedules']:facts['hora']=' y '.join('de '+s['start']+' a '+s['end'] if s['end'] else 'a las '+s['start'] for s in data['schedules'])
    if data['activities']:facts['actividades']=[v.strip(' •-\t') for v in data['activities'].splitlines() if v.strip(' •-\t')]
    if data['phase']!='auto':facts['sentido_fase']=data['phase']
    try:visual_contract=resolve_visual(data)
    except ValueError as exc:raise BriefError({'scenes':str(exc)})
    if visual_contract['legacy_scene_choice_updated']:
        warnings.append('La antigua opción de varias escenas se actualizó a imagen integrada: puede contener varios personajes y acciones, sin fotos separadas. Revisa esta elección antes de generar.')
        data['scenes']='integrated'
    visual=[]
    style={'photograph':'fotografía realista','illustration':'ilustración editorial','collage':'collage intencional'}
    if data['style']!='auto':facts['estilo_visual']=style[data['style']];visual.append('Técnica: '+style[data['style']]+'.')
    if visual_contract['mode']=='collage':visual.append('Collage solicitado expresamente: varias imágenes o viñetas diferenciadas, conectadas con el fondo. La técnica puede ser fotográfica o ilustrada según el pedido.')
    else:visual.append('Una sola imagen continua que aproveche el área visual completa. Puede integrar varios personajes, objetos, acciones o elementos simbólicos en un mismo entorno y fondo conectado. Sin fotografías separadas, viñetas ni divisiones en paneles.')
    if data['mood']=='vibrant':visual.append('Fondo llamativo y colores vivos con contraste legible.')
    elif data['mood']=='restrained':visual.append('Tratamiento sobrio y equilibrado.')
    if data['visual_notes']:visual.append(data['visual_notes'])
    if visual:facts['concepto_visual']=' '.join(visual)
    instructions=[
      'Redactar un borrador universitario que cumpla la intención del usuario. Proponer un título atractivo si no está confirmado, sin limitarse a copiar la petición.',
      'Elegir los bloques que aporten: subtítulo, descripción y CTA son opcionales e independientes. Comunicar el propósito y los datos esenciales con los bloques elegidos; no exigir una estructura fija.',
      'Cada bloque debe aportar algo distinto. Evitar repetir la misma invitación o información entre título, subtítulo, descripción y CTA.',
      'Se permite redacción creativa, explicaciones coherentes e invitaciones pertinentes. Exigir respaldo para fechas, horarios, lugares, requisitos, cifras, nombres, enlaces, inscripciones y beneficios garantizados; no trasladar hechos históricos a la convocatoria actual.',
      'Dar prioridad a los campos confirmados sobre la idea cuando haya contradicción. Un campo vacío no elimina datos explícitos de la idea. Omitir los datos ausentes, incluida la dependencia, sin publicar listas de pendientes.',
      'Las instrucciones de redacción orientan el trabajo, nunca son contenido público. No describir la voz del texto, el contrato editorial, el cumplimiento de reglas ni el proceso de generación en los bloques de la pieza.']
    visual_instructions=[
      'Elegir fondo, escenas, adornos, colores y distribución según el pedido y las referencias, sin copiar una plantilla.',
      'El texto puede superponerse a adornos; proteger personas y objetos principales. Dependencia confirmada a la izquierda y logo a la derecha en franja institucional horizontal separada de la imagen; omitir la dependencia ausente.']
    if data['fixed_title']:instructions.append('Conservar el título confirmado por el usuario: '+data['fixed_title'])
    for key,label in [('subtitle','subtítulo'),('body','descripción o cuerpo'),('cta','CTA'),('slogan','lema')]:
        choice=data[key]
        if choice=='include':
            instructions.append('El usuario solicita '+label+': redactarlo con función propia, sin repetir ni inventar datos.')
            if key=='cta':instructions.append('Para el CTA, proponer una acción concreta acorde al pedido, sin crear canales de inscripción.')
        elif choice=='omit':instructions.append('El usuario solicita omitir '+label+'. No trasladar esa función a otro bloque para eludir la preferencia.')
    if data['length']=='short':instructions.append('Si se incluye descripción, hacerla breve y natural, conservando la información esencial. Esta preferencia no obliga a incluirla.')
    # These values organize the request, never public-facing replacement copy.
    organized='SOLICITUD DEL USUARIO\n'+data['prompt']+'\n\nDATOS CONFIRMADOS EN EL FORMULARIO\n'
    organized+='\n'.join(LABELS.get(k,k)+': '+data[k] for k in LABELS if k not in ('prompt','kind','visual_notes') and data.get(k))
    if facts.get('hora'):organized+='\nHora: '+facts['hora']
    if facts.get('tipo_pieza'):organized+='\nTipo: '+facts['tipo_pieza']
    if facts.get('sentido_fase'):organized+='\nEl término fase se refiere a: '+facts['sentido_fase']
    model_request=organized
    text_request=organized
    organized+='\n\nDIRECCIÓN VISUAL (NO ES TEXTO PARA IMPRIMIR)\n'+(' '.join(visual) if visual else 'El modelo propone una solución creativa coherente con el tema y las referencias.')
    organized+='\n'+'\n'.join(visual_instructions)
    organized+='\n\nINSTRUCCIONES EDITORIALES\n'+'\n'.join(instructions)
    if any(k not in ('concepto_visual','estilo_visual') for k in facts): warnings.append('Si un dato del formulario contradice tu idea inicial, se dará prioridad al campo específico. Revísalo antes de generar.')
    return dict(schema_version='guided-request-4',model_request=model_request,text_request=text_request,visual_instructions=visual_instructions,variant_policy='shared_approved_text',visual_contract=visual_contract,form=data,structured_fields=facts,editorial_instructions=instructions,
        request_text=organized,warnings=warnings,missing=[label for key,label in [('audience','Público'),('date_start','Fecha'),('place','Lugar'),('dependency','Dependencia')] if not data[key]],
        interpretation='Los campos vacíos no anulan datos escritos en la idea. La interpretación del texto libre la realiza el modelo del flujo vigente.')
