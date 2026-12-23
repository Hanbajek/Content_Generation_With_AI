import json
import re
import math
import unicodedata
import hashlib
import sys
import os
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[1]
if str(PROJECT/'modulo_rag_qwen') not in sys.path:
    sys.path.insert(0,str(PROJECT/'modulo_rag_qwen'))
from contrato_editorial import validate_title,validate_phase_meaning,factual_references
from desarrollo_editorial import needs_body,title_is_brief_copy,development_issues
TEXT_PY=Path('@@TEXT_PYTHON@@')
VISION_PY=TEXT_PY  # Qwen2.5-VL en 4 bits: este entorno ya tiene bitsandbytes.
OCR_PY=Path('@@ARCHIVE@@/entornos/extraccion_v8/python.exe')
VISUAL_PY=Path('@@VISUAL_PYTHON@@')
TRAINED_ADAPTER=Path('@@TEXT_ADAPTER@@')
DEFAULT_ADAPTER=TRAINED_ADAPTER if (TRAINED_ADAPTER/'adapter_config.json').exists() else PROJECT/'entrenamiento_qwen3_qlora/models/qwen3_unal_4b_full'
ADAPTER=Path(os.environ.get('UNAL_TEXT_ADAPTER') or DEFAULT_ADAPTER)
CHECKPOINT=Path('@@ARCHIVE@@/entrenamientos/lora_composiciones_v3_300/checkpoint-000900')
PROFILES={'vertical':(1080,1350,768,960),'cuadrado':(1080,1080,768,768),'horizontal':(1600,960,1024,616)}
B1='https://identidad.unal.edu.co/guia-identidad-visual/b-directrices-y-especificaciones/b1-elementos-de-identidad-visual/'
B35='https://identidad.unal.edu.co/guia-identidad-visual/b-directrices-y-especificaciones/b3-aplicaciones/b35-piezas-graficas-y-editoriales/'
C1='https://identidad.unal.edu.co/guia-identidad-visual/c-procedimientos/c1-descarga-e-instalacion-tipografia-ancizar/'

def read(path):
    # Windows can briefly deny access while another process replaces state.json.
    for attempt in range(20):
        try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except (PermissionError,json.JSONDecodeError):
            if attempt==19:raise
            time.sleep(.05)

def save(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    for attempt in range(20):
        try:tmp.replace(path);return
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)

def json_object(raw):
    raw=re.sub(r'<think>.*?</think>','',raw,flags=re.S)
    decoder=json.JSONDecoder()
    for match in re.finditer(r'\{',raw):
        try:
            value,_=decoder.raw_decode(raw[match.start():])
            if isinstance(value,dict): return value
        except json.JSONDecodeError: pass
    raise ValueError('No se encontró un objeto JSON válido en la respuesta del modelo.')


def comparable_input(value):
    """Ausencia y lista vacía de antecedentes son la misma ausencia de hechos."""
    value=dict(value)
    if value.get('datos_historicos') is None:value['datos_historicos']=[]
    if not value['datos_historicos'] and value.get('usar_datos_historicos') is None:
        value['usar_datos_historicos']=False
    return value

def filter_literal_fields(data,request):
    dropped=[]
    for key in ('nombre','fecha','hora','lugar','dependencia','publico_objetivo','informacion_adicional','informacion_pieza','color_palette','estilo_visual','concepto_visual','objetivo','accion_participacion'):
        value=data.get(key) or ''
        if not isinstance(value,str): raise ValueError(f'{key} debe ser una cadena literal o vacía.')
        if value and value.casefold() not in request.casefold():
            dropped.append(dict(field=key,value=value,reason='No es un fragmento literal de la solicitud; no se incorpora como dato confirmado.'))
            value=''
        data[key]=value
    recover_literal_brief_fields(data,request)
    recover_literal_visual_preferences(data,request)
    from desarrollo_editorial import misread_request_name
    if misread_request_name(dict(data,solicitud_original=request)):
        dropped.append(dict(field='nombre',value=data['nombre'],reason='El parser copió el encargo completo como nombre; no hay un título explícito que conservar.'))
        data['nombre']=''
    from instrucciones_editoriales import route_instructions
    route_instructions(data)
    return data,dropped


def recover_literal_brief_fields(data,request):
    """Campos explícitamente rotulados; copiar spans únicos, nunca completar nombres."""
    recovered=[]
    if not data.get('objetivo'):
        candidates=[]
        label=r'(?:^|(?<=[.!?\n]))\s*(?:El\s+)?(?:prop[oó]sito|objetivo)\s*(?:es\b|:)\s*'
        for match in re.finditer(label,request,re.I):
            start=match.end();end=len(request)
            for stop in re.finditer(r'[.!?\n]',request[start:]):
                pos=start+stop.start()
                if request[pos]=='.':
                    token=re.search(r'(\w+)$',request[start:pos])
                    word=token.group(1).casefold() if token else ''
                    if (pos+1<len(request) and request[pos+1].isdigit()) or (len(word)==1 and word.isalpha()) or word in ('dr','dra','sr','sra','prof','ing','etc'):continue
                end=pos;break
            raw=request[start:end];value=raw.strip()
            if value:
                first=start+len(raw)-len(raw.lstrip())
                candidates.append(dict(field='objetivo',value=value,span=[first,first+len(value)],rule='proposito_rotulado_literal'))
        if len(candidates)==1:
            data['objetivo']=candidates[0]['value'];recovered.extend(candidates)
    if not data.get('nombre'):
        matches=list(re.finditer(r'\b(?:titulad[oa]|t[ií]tulo)\s*:?\s*["“]([^"”\n]+)["”]',request,re.I))
        if len(matches)==1:
            match=matches[0];data['nombre']=match.group(1)
            recovered.append(dict(field='nombre',value=match.group(1),span=list(match.span(1)),rule='titulo_entre_comillas'))
    if not data.get('dependencia'):
        def distance(left,right):
            previous=list(range(len(right)+1))
            for i,a in enumerate(left,1):
                row=[i]
                for j,b in enumerate(right,1):row.append(min(row[-1]+1,previous[j]+1,previous[j-1]+(a!=b)))
                previous=row
            return previous[-1]
        candidates=[]
        for match in re.finditer(r'\b(dep\w{5,15})\s*(?::\s*|(?:es\s+)?(?:de\s+)?)([^\n,;.!?]+)',request,re.I):
            if distance(match.group(1).casefold(),'dependencia')>2:continue
            raw=match.group(2);value=raw.strip()
            if not value or len(value)>100:continue
            start=match.start(2)+len(raw)-len(raw.lstrip())
            candidates.append(dict(field='dependencia',value=value,span=[start,start+len(value)],rule='rotulo_dependencia_con_tolerancia_tipografica'))
        if len(candidates)==1:
            data['dependencia']=candidates[0]['value'];recovered.extend(candidates)
    if recovered:data.setdefault('recovered_brief_fields',[]).extend(recovered)
    return data


def recover_literal_visual_preferences(data,request):
    """Recuperar preferencias omitidas usando solo fragmentos exactos del pedido."""
    recovered=[]
    if not data.get('estilo_visual'):
        match=re.search(r'\b(?:c[oó]mic\w*|caricatur\w*|cartoon|ilustraci[oó]n|acuarela)\b',request,re.I)
        if match:
            data['estilo_visual']=match.group(0)
            recovered.append(dict(field='estilo_visual',value=match.group(0),span=list(match.span())))
    if not data.get('concepto_visual'):
        match=re.search(r'\b(?:fondos? decorativos?|decoraciones|escenas? visuales? animadas?|siluetas decorativas?)\b[^.!?;\n]*',request,re.I)
        if match:
            # La dependencia no es una preferencia visual. Conservar el
            # fragmento original, incluidas las negaciones y las faltas.
            value=re.split(r',?\s*\bdependencia\b',match.group(0),maxsplit=1,flags=re.I)[0].rstrip(' ,')
            if value:
                data['concepto_visual']=value
                recovered.append(dict(field='concepto_visual',value=value,span=[match.start(),match.start()+len(value)]))
    if recovered:data.setdefault('recovered_visual_fields',[]).extend(recovered)
    return data

def normalize_visual_regions(regions,size):
    """Qwen2.5-VL usa bbox_2d en píxeles; convertir a nuestro contrato normalizado."""
    if not isinstance(regions,list) or len(regions)>8: raise ValueError('Lista de regiones inválida.')
    width,height=size; result=[]
    for box in regions:
        if box==[]: continue  # Algunos modelos representan una lista vacía como [[]].
        if not isinstance(box,dict): raise ValueError('Región sin objeto de coordenadas.')
        if 'bbox_2d' in box:
            values=box['bbox_2d']
            if not isinstance(values,list) or len(values)!=4: raise ValueError('bbox_2d debe tener cuatro coordenadas.')
            x1,y1,x2,y2=map(float,values)
            if min(x1,y1)<0 or x2>width+1e-6 or y2>height+1e-6 or x2<=x1 or y2<=y1: raise ValueError(f'bbox_2d fuera de la imagen analizada: {values}, {size}')
            normalized=dict(x=x1/width,y=y1/height,width=(x2-x1)/width,height=(y2-y1)/height)
        else:
            normalized={k:float(box[k]) for k in ('x','y','width','height')}
        x,y,w,h=(normalized[k] for k in ('x','y','width','height'))
        if not all(math.isfinite(v) for v in (x,y,w,h)) or min(x,y)<0 or min(w,h)<=0 or x+w>1+1e-9 or y+h>1+1e-9: raise ValueError('Región normalizada fuera de límites.')
        if box.get('label'): normalized['label']=str(box['label'])
        result.append(normalized)
    return result

def check_input(data,allow_missing_event=False):
    from instrucciones_editoriales import route_instructions
    route_instructions(data)
    from desarrollo_editorial import misread_request_name
    if misread_request_name(data):
        data.setdefault('discarded_unconfirmed_fields',[]).append(dict(field='nombre',value=data['nombre'],reason='Encargo completo confundido con un título confirmado.'))
        data['nombre']=''
    for key in ('tipo_pieza','tema'):
        if not isinstance(data.get(key),str) or not data[key].strip(): raise ValueError(f'Falta {key} en la solicitud.')
    if 'es_evento' in data and not isinstance(data['es_evento'],bool): raise ValueError('es_evento debe ser booleano.')
    if not isinstance(data.get('formato','vertical'),str): raise ValueError('formato debe ser texto.')
    profile=data.get('formato','vertical').lower()
    if profile not in PROFILES: raise ValueError('Formato admitido: vertical, cuadrado u horizontal.')
    data['formato']=profile
    data['canvas_width'],data['canvas_height']=PROFILES[profile][:2]
    for key in ('nombre','fecha','hora','lugar','dependencia','publico_objetivo','informacion_adicional'):
        if data.get(key) is None: data[key]=''
        if not isinstance(data[key],str): raise ValueError(f'{key} debe ser texto.')
    if data.get('es_evento') is True:
        missing=[k for k in ('fecha','hora','lugar') if not data.get(k)]
        if missing:
            data['missing_fields']=missing
            if not allow_missing_event: raise ValueError('Para anunciar este evento faltan datos confirmados: '+', '.join(missing))
    return data

def check_content(data,content):
    from calidad_redaccion import repeated_words,cross_field_duplicates,punctuation_issues
    repetitions=repeated_words(data,content)+cross_field_duplicates(data,content)+punctuation_issues(data,content)
    if repetitions:raise ValueError('Revisión de redacción pendiente: '+'; '.join(repetitions))
    development=development_issues(data,content)
    if development:raise ValueError('Desarrollo editorial pendiente: '+'; '.join(development))
    from orientacion_editorial import reader_message_issues
    editorial_issues=reader_message_issues(data,content)
    if editorial_issues:raise ValueError('Revisión editorial pendiente (no es invención factual): '+ '; '.join(editorial_issues))
    for key in ('titulo','subtitulo','descripcion','cta','lema'):
        value=content.get(key)
        if key!='titulo' and value is None: content[key]=''; continue
        if not isinstance(value,str) or (key=='titulo' and not value.strip()): raise ValueError(f'Contenido generado sin {key} válido.')
        content[key]=value.strip()
    validate_title(data,content['titulo'])
    if title_is_brief_copy(data,content['titulo']):
        raise ValueError('El titulo copia instrucciones del pedido; redactar un encabezado para el lector.')
    if needs_body(data) and not content['descripcion']:
        raise ValueError('La pieza requiere desarrollar el cuerpo desde el tema y la finalidad confirmados; no basta titulo y datos.')
    contract=data.get('brief_editorial',{}).get('content_contract',{})
    # Longitud y repeticion son orientaciones editoriales. El compositor mide
    # ajuste y legibilidad con las dimensiones y fuentes reales, sin truncar.
    for key in ('descripcion','cta'):
        if contract.get('description_required' if key=='descripcion' else 'cta_required') and not content[key]:
            raise ValueError(f'El brief requiere {key}: no basta con título y fecha.')
    # La fidelidad tematica se audita semanticamente. Ajedrez, rugby o pausas
    # activas no necesitan incluir literalmente la palabra "deportivo".
    if data.get('sentido_fase')=='lugar' and re.search(r'convocatoria\s+(?:de\s+)?(?:la\s+)?(?:segunda\s+)?fase',content['titulo'],re.I):
        raise ValueError('La fase es un lugar confirmado, no una etapa de la convocatoria.')
    allowed=' '.join(str(data.get(k) or '') for k in ('tipo_pieza','tema','nombre','fecha','hora','lugar','publico_objetivo','dependencia','informacion_adicional','informacion_pieza','solicitud_original','objetivo','accion_participacion','contenido_referencia')).casefold()
    allowed+=' '+' '.join(factual_references(data)).casefold()
    generated=' '.join(content.get(k) or '' for k in ('titulo','subtitulo','descripcion','cta','lema'))
    validate_phase_meaning(data,generated)
    if contract.get('description_required'):
        def normalized(s):
            return ''.join(c for c in unicodedata.normalize('NFD',s.casefold()) if not unicodedata.combining(c))
        # La ausencia de la palabra literal del publico en el cuerpo no prueba
        # que la invitacion lo excluya. Puede estar en subtitulo o parafraseado.
        # Su fidelidad se compara semanticamente en la auditoria del conjunto.
        for term in ('requisit','inscri','cupos','certificad'):
            if term in normalized(generated) and term not in normalized(allowed):
                raise ValueError('El contenido menciona condiciones de participación no confirmadas: '+term)
    def canonical(value):
        value=''.join(c for c in unicodedata.normalize('NFD',value.casefold()) if not unicodedata.combining(c))
        return ' '.join(value.split())
    activities=data.get('actividades',[])
    if not isinstance(activities,list) or any(not isinstance(s,str) or not s.strip() for s in activities):
        raise ValueError('La lista de actividades confirmadas debe contener nombres no vacíos.')
    missing=[s for s in activities if canonical(s) not in canonical(generated)]
    if missing: raise ValueError('El contenido omitió actividades confirmadas: '+', '.join(missing))
    if re.search(r'\bsibu\b',data.get('accion_participacion',''),re.I) and not re.search(r'\bsibu\b',generated,re.I):
        raise ValueError('El contenido omitió el canal de inscripción SIBU confirmado por el usuario.')
    # am/pm pegado a la cifra no convierte 3:30 en un dato distinto de 3:30 pm.
    pattern=r'https?://\S+|[\w.+-]+@[\w.-]+|\b\d+(?::\d+)?(?=\b|[ap]\.?m\.?(?!\w))'
    allowed_tokens={v.casefold().rstrip('.,;!?)') for v in re.findall(pattern,allowed)}
    for token in re.findall(pattern,generated):
        if token.casefold().rstrip('.,;!?)') not in allowed_tokens: raise ValueError(f'Dato no confirmado en el texto generado: {token}')
    from cobertura_contenido import check_concepts
    check_concepts(data,content)
    return True


def check_visual_evidence(analysis):
    """No aceptar un false del VLM si sus propias notas detectan una marca."""
    assessment=analysis.get('assessment',{})
    scan=analysis.get('independent_text_scan')
    if scan is not None and scan.get('status')!='clear':
        raise ValueError('El escaneo OCR independiente detectó regiones de texto/pseudotexto o no pudo verificar la base.')
    if scan is not None:
        path=Path(analysis['image'])
        if not path.is_file() or scan.get('sha256')!=hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError('El escaneo OCR no corresponde a los píxeles actuales de la base.')
    evidence=' '.join([analysis.get('description',''),assessment.get('notes','')]+[b.get('label','') for b in assessment.get('protected_regions',[])])
    evidence=re.sub(r'\b(?:no|without|absence of|free of)\b[^.;\n]{0,100}\b(?:logos?|watermarks?|emblems?|badges?)\b','',evidence,flags=re.I)
    if re.search(r'\b(?:logos?|watermarks?|emblems?|badges?)\b',evidence,re.I):
        raise ValueError('La descripción o las regiones detectan logo/marca generada, aunque text_present sea false. Base rechazada.')


def separate_empty_regions(assessment):
    """Corregir contradiccion de etiquetas: fondo vacio no es un sujeto."""
    protected=[]; moved=[]
    for box in assessment['protected_regions']:
        label=box.get('label','').strip().casefold()
        if re.fullmatch(r'(?:solid [\w ]*(?:color|background)|(?:blank|empty|plain|uniform)(?: (?:area|space|region|background))?|background(?: area)?)',label):
            moved.append(box)
        else: protected.append(box)
    return dict(assessment,protected_regions=protected,text_regions=(assessment.get('text_regions',[])+moved)[:8],
                region_reclassifications=assessment.get('region_reclassifications',[])+[dict(label=b.get('label'),reason='La etiqueta describe fondo vacío, no persona u objeto protegido.') for b in moved])

RULES=[
 dict(id='unal_identificador',titulo='Identificador institucional',fuente=B1,texto='El logosímbolo conserva escudo y nombre juntos, sin deformar sus proporciones. La protección equivale a un cuarto de la altura del escudo. No generar ni reconstruir logos con difusión.'),
 dict(id='unal_franja',titulo='Franja para piezas gráficas',fuente=B35,texto='En piezas gráficas: un logosímbolo a la derecha de la franja; dependencia en Ancízar a la izquierda o en el área editable. La altura depende del identificador y su protección. El 10 por ciento del prototipo es operativo, no una regla oficial.'),
 dict(id='unal_ancizar',titulo='Tipografía institucional',fuente=C1,texto='Usar la familia institucional Ancízar. C1 enlaza Google Fonts para su descarga. Mantener textos completos y legibles. El prototipo usa Ancízar Sans con pesos 400 y 700.'),
]
