"""Versiones persistentes y producto revisable, separado de la ejecucion."""
import copy,hashlib,json,os,re,uuid
from pathlib import Path

FIELDS=('titulo','subtitulo','descripcion','cta','lema')
ACTIVE=None
def atomic(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    with temporary.open('w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2);stream.flush();os.fsync(stream.fileno())
    os.replace(temporary,path)
def fingerprint(content):return hashlib.sha256(json.dumps(content,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
def canonical(value):return ' '.join(re.findall(r'\w+',str(value or '').casefold()))
def content_from_raw(raw):
    source=raw.strip()
    if source.startswith('```'):source=re.sub(r'^```(?:json)?\s*|\s*```$','',source)
    try:value=json.loads(source)
    except (ValueError,TypeError):return None
    if not isinstance(value,dict) or not isinstance(value.get('titulo'),str) or not value['titulo'].strip():return None
    if not set(value)<=set(FIELDS) or any(v is not None and not isinstance(v,str) for v in value.values()):return None
    return {k:value.get(k) for k in FIELDS if k!='lema' or k in value}
def assess(data,content,audit=None):
    audit=audit or {};notes=[];risks=[]
    # Solo cifras actuales aportadas, no documentos recuperados ni texto generado.
    source_fields=('tipo_pieza','tema','nombre','fecha','hora','lugar','publico_objetivo','objetivo','accion_participacion','informacion_adicional','informacion_pieza','contenido_referencia','actividades','solicitud_original')
    reference=json.dumps({k:data[k] for k in source_fields if k in data},ensure_ascii=False)
    numbers=lambda text:{float(n.replace(',','.')) for n in re.findall(r'\d+(?:[.,]\d+)?',text) if float(n.replace(',','.'))!=0}
    extra=numbers(' '.join(content.get(k) or '' for k in FIELDS))-numbers(reference)
    if extra:risks.append('Cifras sin coincidencia en los datos aportados: '+', '.join(map(str,sorted(extra))))
    unsupported=audit.get('unsupported_claims',[])
    risks.extend('Afirmacion cuestionada por el auditor: '+str(v) for v in unsupported)
    if audit.get('deterministic_alerts'):risks.extend(str(v.get('motivo',v)) for v in audit['deterministic_alerts'])
    required=data.get('brief_editorial',{}).get('content_contract',{})
    missing=[k for k,flag in [('titulo','title_required'),('subtitulo','subtitle_required'),('descripcion','description_required'),('cta','cta_required')] if required.get(flag) and not content.get(k)]
    coverage=audit.get('missing_confirmed_data',[])
    repetition=0;broken=0;overflow=0
    for key in FIELDS:
        text=(content.get(key) or '').replace('\\n','\n')
        paragraphs=[canonical(p) for p in re.split(r'\n\s*\n',text) if p.strip()]
        duplicate=len(paragraphs)-len(set(paragraphs));repetition+=duplicate
        if duplicate:notes.append(key+': parrafos repetidos.')
        sentences=[canonical(p) for p in re.split(r'(?<=[.!?])\s+',text) if len(canonical(p).split())>=5]
        repeated=len(sentences)-len(set(sentences));repetition+=repeated
        if repeated:notes.append(key+': enunciados repetidos.')
        if re.search(r'^\s*(?:La|El|Los|Las)\s+(?:permanecer[aá]|estar[aá]|ser[aá])\b',text):
            broken+=1;notes.append(key+': posible sujeto perdido durante la revision.')
        limit=required.get('description_max_chars',360) if key=='descripcion' else required.get('subtitle_max_chars',90) if key=='subtitulo' else None
        if limit and len(text)>limit:
            overflow+=len(text)-limit;notes.append(f'{key}: {len(text)} caracteres, orientacion {limit}.')
        if re.search(r'pendientes? de confirmaci[oó]n|sin confirmar detalles',text,re.I) and not data.get('publicar_pendientes'):
            notes.append(key+': menciona preparacion pendiente; revisar pertinencia para el publico.')
    if missing:notes.append('Campos expresamente pedidos ausentes: '+', '.join(missing))
    notes+=list(audit.get('editorial_issues',[]))
    verified=audit.get('factual_valid') is True
    if not audit:notes.append('Respaldo factual todavia no auditado.')
    # Orden operativo, no metrica de calidad: alertas verificables, finalidad,
    # cobertura, coherencia, duplicaciones y ajuste; desempate por auditoria.
    rank=(len(risks),int(bool(audit.get('missing_purpose'))),len(missing)+len(coverage),broken,repetition,len(notes),overflow,int(not verified))
    return dict(rank=list(rank),risks=list(dict.fromkeys(risks)),notes=list(dict.fromkeys(notes)),factual_verified=verified,
                warning='Ausencia de alerta no prueba veracidad; orden heuristico, no puntuacion semantica validada.')

class Store:
    def __init__(self,folder,data):
        self.folder=Path(folder);self.data=copy.deepcopy(data);self.versions=self.folder/'borradores'
        self.versions.mkdir(parents=True,exist_ok=True)
        self.rows=[json.loads(p.read_text('utf-8')) for p in sorted(self.versions.glob('*.json'))]
        previous=self.folder/'producto_disponible.json'
        saved=json.loads(previous.read_text('utf-8')) if previous.exists() else {}
        self.execution='running';self.technical=list(saved.get('technical_observations',[]))
        self.publish()
    def add(self,content,event,audit=None,source='live_model'):
        if not isinstance(content,dict) or not isinstance(content.get('titulo'),str) or not content['titulo'].strip():return None
        if not set(content)<=set(FIELDS) or any(v is not None and not isinstance(v,str) for v in content.values()):return None
        row=dict(version=len(self.rows)+1,content=copy.deepcopy(content),event=event,source=source,
            fingerprint=fingerprint(content),audit=copy.deepcopy(audit),assessment=assess(self.data,content,audit))
        atomic(self.versions/f"{row['version']:04d}.json",row);self.rows.append(row);self.publish();return row
    def best(self):
        if not self.rows:return None
        # Actualizar solo el conocimiento factual de versiones EXACTAMENTE iguales.
        observations={}
        for row in self.rows:
            if row.get('audit'):observations[row['fingerprint']]=row['audit']
        candidates=[]
        for row in self.rows:
            candidate=copy.deepcopy(row);candidate['audit']=observations.get(row['fingerprint'])
            candidate['assessment']=assess(self.data,row['content'],candidate['audit']);candidates.append(candidate)
        return min(candidates,key=lambda r:tuple(r['assessment']['rank']))
    def publish(self):
        best=self.best()
        if best:
            review=best['assessment'];notes=review['notes']+review['risks']
            status='borrador_con_observaciones' if notes or self.technical else 'borrador_disponible'
            product=dict(status=status,contenido_generado=best['content'],selected_version=best['version'],
                factual_verified=review['factual_verified'],human_approved=False,observaciones=notes,
                source=best['source'],selection_policy='factual alerts, purpose, coverage, coherence, redundancy, readability; heuristic',
                versions=len(self.rows))
        else:
            # No atribuir una redaccion al modelo si no llego a generarla.
            product=dict(status='solicitud_recuperada',contenido_generado={},human_approved=False,
                confirmed_request=self.data,observaciones=['Todavia no hay redaccion recuperable del modelo. Se conserva la solicitud para el editor.'],versions=0)
        product.update(execution_status=self.execution,technical_observations=self.technical)
        atomic(self.folder/'producto_disponible.json',product);return product
    def finish(self,status,error=None):
        self.execution=status
        if error:self.technical.append(str(error))
        return self.publish()

def activate(folder,data):
    global ACTIVE
    ACTIVE=Store(folder,data);return ACTIVE
def checkpoint(content,event,audit=None):
    if ACTIVE is not None:return ACTIVE.add(content,event,audit)
def checkpoint_raw(raw,event):
    content=content_from_raw(raw)
    if content is not None:return checkpoint(content,event)
