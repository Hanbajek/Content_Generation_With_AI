"""Cobertura compartida del redactor y auditor: omisiones frente a invenciones."""
import re
import unicodedata


def normalized(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',str(text).casefold())
                            if not unicodedata.combining(c)).split())


def reader_detail(value):
    """Separar metainstrucciones reconocibles sin borrar negaciones factuales."""
    if not isinstance(value,str):return value
    from instrucciones_editoriales import split_instructions
    value,_=split_instructions(value)
    sentences=re.split(r'(?<=[.!?])\s+',value)
    controls=r'^(?:es (?:un|una) (?:ejemplo|campana|pieza) (?:informativ\w* )?(?:general )?de prueba|no anuncies (?:una? )?(?:fecha|horario|lugar|inscripcion)|no es obligatorio incluir|no atribuyas una dependencia)\b'
    def is_control(sentence):
        text=normalized(sentence)
        return bool(re.search(controls,text) or
                    (re.match(r'^no hay (?:fecha|horario|lugar|inscripcion)\b',text) and re.search(r'\b(?:confirmad\w*|definid\w*)\b',text)))
    return ' '.join(s for s in sentences if not is_control(s)).strip()


def audience_is_context(data):
    """Solo colectivos generales, sin restricciones ni carreras inferidas."""
    audience=normalized(data.get('publico_objetivo') or '').strip(' .')
    return bool(re.fullmatch(r'(?:(?:a|para|dirigid[oa]s? a) )?(?:todos? (?:los|las) )?(?:estudiantes?|alumnado|comunidad universitaria)(?: de la universidad)?(?: que quieran participar)?',audience))


def editorial_context(data):
    return dict(publico=data.get('publico_objetivo') or '',
                mencion_publico='opcional' if audience_is_context(data) else 'conservar alcance especifico',
                criterio='El publico general orienta tono y vocabulario; no hace falta nombrarlo literalmente. No ampliar ni restringir destinatarios ni inventar condiciones.')


def requirements(data):
    if not data.get('brief_editorial',{}).get('content_contract',{}).get('preserve_relevant_facts'):
        return []
    # La logística y la dependencia ya se exportan desde campos estructurados.
    return [dict(id=key,detalle=reader_detail(data[key])) for key in
            ('publico_objetivo','informacion_adicional','informacion_pieza','actividades','accion_participacion')
            if data.get(key) not in (None,'',[]) and reader_detail(data[key]) not in ('',None,[])
            and not (key=='publico_objetivo' and audience_is_context(data))
            and not is_editorial_purpose_copy(data,key)]


def is_editorial_purpose_copy(data,key):
    """Una intención duplicada no es un hecho adicional para imprimir.

    El objetivo se conserva en facts/finalidad; no se omiten detalles distintos.
    """
    if key not in ('informacion_adicional','informacion_pieza'):return False
    value=normalized(data.get(key) or '').rstrip(' .!')
    purpose=normalized(data.get('objetivo') or '').rstrip(' .!')
    return bool(value and value==purpose and re.match(r'^recordar (?:cuando|donde|como|que)\b',value))


def concept_omissions(data,content):
    """Regresiones léxicas acotadas; la cobertura general se audita con citas."""
    shown=normalized(' '.join(content.get(k) or '' for k in ('titulo','subtitulo','descripcion','cta','lema')))
    concepts=[(r'\bdocentes?\b',r'\b(?:docentes?|profesor\w*|personal academico)\b','docentes'),
              (r'\badministrativ\w*\b',r'\badministrativ\w*\b','administrativos'),
              (r'\bestudiantes?\b',r'\b(?:estudiantes?|alumn\w*)\b','estudiantes'),
              (r'\bexpert\w*\b',r'\b(?:expert\w*|especialistas?)\b','expertos')]
    missing=[]
    for item in requirements(data):
        source=normalized(item['detalle'])
        for pattern,synonyms,label in concepts:
            if re.search(pattern,source) and not re.search(synonyms,shown):
                missing.append(dict(id=item['id'],detalle=label))
    return missing


def check_concepts(data,content):
    missing=concept_omissions(data,content)
    if missing:
        raise ValueError('El texto omite datos confirmados que no aparecen en otro bloque: '+
                         ', '.join(f"{m['id']}: {m['detalle']}" for m in missing)+
                         '. Inclúyelos en subtítulo, cuerpo o CTA, sin repetir la logística.')


def output_catalog(content,data=None):
    """Texto redactado y valores confirmados que el compositor muestra aparte.

    Los IDs T01-T05 permanecen estables. T06-T09 no prueban que el modelo
    haya redactado un dato: identifican exclusivamente sus cuadros propios.
    """
    rows=[dict(id=f'T{i:02d}',campo=key,texto=content[key])
          for i,key in enumerate(('titulo','subtitulo','descripcion','cta','lema'),1) if content.get(key)]
    for i,key in enumerate(('fecha','hora','lugar','dependencia'),6):
        value=(data or {}).get(key)
        if isinstance(value,str) and value.strip():
            rows.append(dict(id=f'T{i:02d}',campo=key,texto=value,origen='bloque_confirmado_del_compositor'))
    return rows


def coverage_key(value):
    value=re.sub(r'(?<=\d)\s*([ap])\s*\.?\s*m\.?\b',r' \1m',normalized(value))
    return ' '.join(re.findall(r'\w+',value))


def literal_coverage_ids(data,content,item):
    """Resolver solo citas literales o una frase puramente logistica.

    Las parafrasis y los detalles mixtos con contenido adicional siguen
    necesitando auditoria semantica; no se consideran cubiertos por semejanza.
    """
    detail=item['detalle']
    if not isinstance(detail,str):return None
    source=coverage_key(detail)
    catalog=output_catalog(content,data)
    for row in catalog:
        if source and source in coverage_key(row['texto']):return [row['id']]
    residual=' '+source+' ';ids=[]
    for row in catalog:
        if row.get('origen')!='bloque_confirmado_del_compositor':continue
        value=coverage_key(row['texto'])
        if value and ' '+value+' ' in residual:
            residual=residual.replace(' '+value+' ',' ',1);ids.append(row['id'])
    if not ids:return None
    # Vocabulario funcional cerrado: cualquier otro token conserva la necesidad
    # de comprobacion semantica. Un nombre, una negacion o un requisito no se borra.
    scaffold={'se','dara','realizara','tendra','lugar','el','la','las','los','en','desde','de','del',
              'a','hasta','entre','y','por','parte','dependencia','fecha','hora','horario','sede'}
    def label_typo(token):
        # Mismo margen de errores que la recuperacion del rotulo en el brief.
        target='dependencia';previous=list(range(len(target)+1))
        for i,a in enumerate(token,1):
            current=[i]
            for j,b in enumerate(target,1):current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(a!=b)))
            previous=current
        return previous[-1]<=2
    if all(token in scaffold or label_typo(token) for token in residual.split()):return ids
    return None


def coverage_evidence_ids(data,content,item):
    """Excluir cuadros ajenos; esto no decide si el contenido cubre el dato."""
    detail=coverage_key(item['detalle'])
    return [row['id'] for row in output_catalog(content,data)
            if row.get('origen')!='bloque_confirmado_del_compositor'
            or (coverage_key(row['texto']) and coverage_key(row['texto']) in detail)]


def finalize_coverage(data,content,response):
    required=requirements(data)
    if not required:return dict(required=[],missing=[],evaluations=[])
    rows=response.get('cobertura_datos')
    if not isinstance(rows,list):raise ValueError('Falta cobertura_datos para comprobar las omisiones del pedido.')
    by_id={item['id']:item for item in required};seen=set();checked=[];missing=[]
    outputs={item['id']:item for item in output_catalog(content,data)}
    generated='\n'.join(item['texto'] for item in outputs.values())
    for row in rows:
        if not isinstance(row,dict) or row.get('id') not in by_id or row['id'] in seen:
            raise ValueError('Cobertura con ID desconocido o duplicado.')
        seen.add(row['id']);status=row.get('estado')
        if 'evidencia_ids' in row:
            supplied=row['evidencia_ids']
            if not isinstance(supplied,list) or any(not isinstance(i,str) or i not in outputs for i in supplied):
                raise ValueError('IDs de cobertura desconocidos: '+row['id'])
        elif 'evidencia_textual' in row:
            supplied=row['evidencia_textual']
            if not isinstance(supplied,list) or any(not isinstance(q,str) or not q.strip() or normalized(q) not in normalized(generated) for q in supplied):
                raise ValueError('La cita de cobertura no pertenece a la salida: '+row['id'])
        literal_ids=literal_coverage_ids(data,content,by_id[row['id']])
        if literal_ids:
            row=dict(row,estado='presente',evidencia_ids=literal_ids,
                     evidencia_ids_modelo=row.get('evidencia_ids'),
                     comprobacion='cobertura literal verificada por programa, sin generar texto')
            status='presente'
        if 'evidencia_ids' in row:
            ids=row['evidencia_ids']
            if not isinstance(ids,list) or any(not isinstance(i,str) or i not in outputs for i in ids):
                raise ValueError('Cobertura '+row['id']+': usa solo IDs Txx de catalogo_texto_generado, no IDs Fxx ni frases fuente.')
            quotes=[outputs[i]['texto'] for i in ids]
            if status=='presente' and not literal_ids:
                detail=coverage_key(by_id[row['id']]['detalle'])
                for i in ids:
                    output=outputs[i]
                    if output.get('origen')=='bloque_confirmado_del_compositor' and coverage_key(output['texto']) not in detail:
                        raise ValueError('Cita de cuadro ajeno al dato de cobertura: '+row['id']+' / '+i)
                # Si el detalle contiene varios hechos estructurados, citar
                # solo uno no demuestra que los demas esten comunicados.
                cited=' '.join(coverage_key(q) for q in quotes)
                for output in outputs.values():
                    value=coverage_key(output['texto'])
                    if output.get('origen')=='bloque_confirmado_del_compositor' and value and value in detail and value not in cited:
                        raise ValueError('Cobertura sin cita del cuadro confirmado '+output['campo']+': '+row['id'])
        else:quotes=row.get('evidencia_textual')
        if status not in ('presente','omitido') or not isinstance(quotes,list):
            raise ValueError('Cobertura requiere estado presente/omitido y evidencia_textual como lista.')
        if any(not isinstance(q,str) or not q.strip() or normalized(q) not in normalized(generated) for q in quotes):
            raise ValueError('La evidencia de cobertura debe citar texto realmente generado; ID: '+row['id']+', citas: '+str(quotes))
        if status=='presente' and not quotes:raise ValueError('Dato declarado presente sin cita del texto.')
        if status=='omitido':missing.append(by_id[row['id']])
        checked.append(dict(row,evidencia_textual=quotes))
    if seen!=set(by_id):raise ValueError('Cobertura incompleta: faltan datos del checklist.')
    missing.extend(concept_omissions(data,content))
    return dict(required=required,missing=missing,evaluations=checked,
                scope='Citas verificadas y señales léxicas acotadas; la equivalencia semántica sigue siendo heurística.')
