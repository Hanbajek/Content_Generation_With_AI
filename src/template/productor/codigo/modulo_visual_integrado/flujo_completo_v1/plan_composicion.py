"""Contrato de planificación multimodal: unidades literales y retícula libre medida."""
import re
from PIL import ImageOps
from layout_automatico import editorial_role
from componer import FIELDS, load_font, wrap_exact, footer_geometry, validate_geometry, validate_text_coverage
from paleta_editorial import panel_colors


def allocation_schema(job):
    def obj(properties):
        return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
    W,H=job['canvas']['width'],job['canvas']['height']
    # Limitar columnas por ancho de lectura, no por una plantilla de evento.
    max_columns=max(1,min(3,int(.93*W/(360*min(W,H)/1080))))
    position=dict(row=dict(type='integer',enum=[0,1,2,3]),column=dict(type='integer',enum=list(range(max_columns))))
    styles=dict(emphasis=dict(type='string',enum=['normal','strong','lead','display']),
        color_role=dict(type='string',enum=['encabezado','subencabezado','explicacion','datos','accion']),
        join_previous=dict(type='boolean'))
    if job.get('composition_engine')=='adaptive_content':
        return obj(dict(design_intent=obj(dict(image_position=dict(type='string',enum=['automatic','left','center','right']),
            image_weight=dict(type='string',enum=['balanced','dominant']))),
            units=obj({u['id']:obj(styles) for u in text_units(job)}),rationale=dict(type='string',maxLength=220)))
    assignment=obj(dict(**position,**styles))
    return obj(dict(grid_weights=obj({str(row):dict(type='array',items=dict(type='number',enum=[.5,1,1.5,2]),minItems=1,maxItems=max_columns) for row in range(4)}),
        image=obj(position),title_position=obj(position),
        units=obj({u['id']:obj(styles) if u['field']=='titulo' else assignment for u in text_units(job)}),
        rationale=dict(type='string',maxLength=180)))


def allocation_to_plan(job,value):
    """Traducir decisiones del modelo sin cambiar sus posiciones ni sus estilos."""
    units=text_units(job); assignment={key:dict(choice) for key,choice in value['units'].items()}
    if 'title_position' in value:
        for unit in units:
            if unit['field']=='titulo':assignment[unit['id']].update(value['title_position'])
    if set(assignment)!={u['id'] for u in units}:
        raise ValueError('Debe haber una decisión por cada unidad literal, exactamente una vez.')
    if job.get('composition_engine')=='adaptive_content':
        groups=[]
        for unit in units:
            choice=assignment[unit['id']]
            extra={key:choice[key] for key in ('surface','region') if key in choice}
            same=groups and groups[-1]['field']==unit['field'] and groups[-1]['end']==unit['start'] and all(
                groups[-1][key]==choice[key] for key in ('emphasis','color_role'))
            same=same and all(groups[-1].get(key)==choice.get(key) for key in ('surface','region'))
            if same and choice['join_previous']:
                groups[-1]['unit_ids'].append(unit['id']);groups[-1]['end']=unit['end']
            else:
                groups.append(dict(field=unit['field'],end=unit['end'],unit_ids=[unit['id']],
                    emphasis=choice['emphasis'],color_role=choice['color_role'],**extra))
        return dict(rows=[dict(cells=[dict(kind='text',groups=[{k:g[k] for k in ('unit_ids','emphasis','color_role','surface','region') if k in g} for g in groups]),
                                     dict(kind='image')])],design_intent=value.get('design_intent',{}),
            rationale=value.get('rationale',''),geometry_execution='adaptive_content_optimizer')
    rows=[]
    for row in range(4):
        weights=value['grid_weights'][str(row)]
        cells=[]
        for column,weight in enumerate(weights):
            members=[u for u in units if assignment[u['id']]['row']==row and assignment[u['id']]['column']==column]
            is_image=value['image']==dict(row=row,column=column)
            if is_image and members:
                raise ValueError(f'Celda de imagen ({row},{column}) contiene texto: {[u["id"] for u in members]}. Mover la imagen o esas unidades a otra celda.')
            if is_image:
                cells.append(dict(kind='image',weight=weight));continue
            if not members:
                cells.append(dict(kind='spacer',weight=weight));continue
            groups=[]
            for unit in members:
                choice=assignment[unit['id']]
                same=groups and groups[-1]['field']==unit['field'] and groups[-1]['end']==unit['start'] and all(
                    groups[-1][key]==choice[key] for key in ('emphasis','color_role'))
                if choice['join_previous'] and same:
                    groups[-1]['unit_ids'].append(unit['id']);groups[-1]['end']=unit['end']
                else:
                    groups.append(dict(unit_ids=[unit['id']],field=unit['field'],end=unit['end'],
                        emphasis=choice['emphasis'],color_role=choice['color_role']))
            cells.append(dict(kind='text',weight=weight,groups=[{k:g[k] for k in ('unit_ids','emphasis','color_role')} for g in groups]))
        for unit in units:
            choice=assignment[unit['id']]
            if choice['row']==row and choice['column']>=len(weights):
                raise ValueError(f'{unit["id"]}: columna {choice["column"]} no existe en fila {row}. Ampliar grid_weights o cambiar columna.')
        if value['image']['row']==row and value['image']['column']>=len(weights):
            raise ValueError('La columna de imagen no existe en su fila.')
        if any(c['kind']!='spacer' for c in cells):
            rows.append(dict(cells=cells))
    return dict(rows=rows,rationale=value.get('rationale',''))


def text_units(job):
    units=[]
    for field in FIELDS:
        text=job['texts'].get(field) or ''
        if not text:
            continue
        if field=='descripcion' and job.get('composition_engine')=='adaptive_content':
            cursor=0;index=0
            ends=[m.end() for m in re.finditer(r'\n+|[.!?][ \t]+(?=[¡¿A-ZÁÉÍÓÚÑ])',text)]
            for end in [*ends,len(text)]:
                if end<=cursor or not text[cursor:end].strip():continue
                if end<len(text) and not text[end:].strip():continue
                units.append(dict(id=f'{field}_{index}',field=field,start=cursor,end=end,text=text[cursor:end]))
                cursor=end;index+=1
            if cursor<len(text) and units and units[-1]['field']==field:
                units[-1].update(end=len(text),text=text[units[-1]['start']:])
            continue
        pattern=r'\S+\s*' if field=='titulo' else r'[^\n]+(?:\n+|$)'
        matches=list(re.finditer(pattern,text))
        # Los espacios iniciales permanecen en el primer fragmento.
        for index,match in enumerate(matches):
            start=0 if index==0 else matches[index-1].end()
            end=len(text) if index==len(matches)-1 else match.end()
            units.append(dict(id=f'{field}_{index}',field=field,start=start,end=end,text=text[start:end]))
    return units


def compile_plan(job,image,plan):
    if job.get('composition_engine')=='adaptive_content':
        from equilibrio_composicion import optimize_composition
        return optimize_composition(job,image,plan)
    units=text_units(job); by_id={u['id']:u for u in units}
    rows=plan.get('rows')
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError('Se necesitan entre una y seis filas.')
    used=[]; image_count=0
    for row in rows:
        cells=row.get('cells',[])
        if not 1<=len(cells)<=3:
            raise ValueError('Cada fila admite de una a tres celdas.')
        for cell in cells:
            weight=cell.get('weight',1)
            if type(weight) not in (int,float) or not .25<=weight<=4:
                raise ValueError('Peso de columna fuera de rango .25–4.')
            if cell.get('kind')=='image':
                image_count+=1
                if cell.get('groups'):
                    raise ValueError('No poner texto en la celda de imagen.')
                continue
            if cell.get('kind')=='spacer':
                if cell.get('groups'):raise ValueError('Espaciador con texto.')
                continue
            if cell.get('kind')!='text' or not cell.get('groups'):
                raise ValueError('Celda textual sin grupos.')
            for group in cell['groups']:
                ids=group.get('unit_ids')
                if not isinstance(ids,list) or not ids or any(i not in by_id for i in ids):
                    raise ValueError('Use ONLY these exact unit IDs: '+', '.join(by_id))
                fragments=[by_id[i] for i in ids]
                if len({u['field'] for u in fragments})!=1 or any(a['end']!=b['start'] for a,b in zip(fragments,fragments[1:])):
                    raise ValueError('Un grupo solo puede unir unidades contiguas de la misma función.')
                used.extend(ids)
                if group.get('emphasis','normal') not in ('normal','strong','lead','display'):
                    raise ValueError('Énfasis tipográfico desconocido.')
    if image_count!=1:
        raise ValueError('Reservar exactamente una celda para la imagen completa.')
    if sorted(used)!=sorted(by_id):
        missing=[i for i in by_id if i not in used]
        duplicate=[i for i in set(used) if used.count(i)>1]
        raise ValueError(f'Use every unit once. Missing: {missing}; duplicated: {duplicate}.')
    for field in FIELDS:
        if [i for i in used if by_id[i]['field']==field]!=[u['id'] for u in units if u['field']==field]:
            raise ValueError('Conservar el orden de lectura dentro de cada función: '+field)
    W,H=job['canvas']['width'],job['canvas']['height']; band,_,_=footer_geometry(job); B=H-band
    ratio=min(W,H)/1080; gap=18*ratio; pad=12*ratio; width=.93*W; available=.95*B
    for scale in (1.,.9,.8):
        measured=[]
        for row in rows:
            cells=row['cells']; total=sum(c.get('weight',1) for c in cells)
            measured_cells=[]
            for cell in cells:
                w=(width-gap*(len(cells)-1))*cell.get('weight',1)/total
                if cell['kind']=='spacer':
                    measured_cells.append(dict(width=w,height=0,image=False,groups=[]));continue
                if cell['kind']=='image':
                    measured_cells.append(dict(width=w,height=.30*B,image=True)); continue
                groups=[]
                for group in cell['groups']:
                    selected=[by_id[i] for i in group['unit_ids']]; field=selected[0]['field']
                    text=job['texts'][field][selected[0]['start']:selected[-1]['end']].strip()
                    emphasis=group.get('emphasis','normal')
                    size=round(dict(titulo=64,subtitulo=32,descripcion=30,informacion=28,cta=31)[field]*ratio*scale*
                               dict(normal=1,strong=1,lead=1.13,display=1.25)[emphasis])
                    bold=field in ('titulo','cta') or emphasis in ('strong','display')
                    font=load_font(size,bold); lines=wrap_exact(text,font,w-2*pad)
                    minimum=round((40 if field=='titulo' else 24)*ratio)
                    while lines is None and size>minimum:
                        size-=1;font=load_font(size,bold);lines=wrap_exact(text,font,w-2*pad)
                    a,d=font.getmetrics()
                    # Si falla el tamaño preferido, probar la siguiente escala
                    # legible antes de pedir otra composición al modelo.
                    h=float('inf') if lines is None else (len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+2
                    role=group.get('color_role',editorial_role(field))
                    if role not in ('encabezado','subencabezado','explicacion','datos','accion'):
                        raise ValueError('Rol cromático inválido.')
                    groups.append(dict(field=field,start=selected[0]['start'],end=selected[-1]['end'],
                                       size=size,bold=bold,height=h,role=role))
                height=sum(g['height']+2*pad for g in groups)+gap*(len(groups)-1)
                measured_cells.append(dict(width=w,height=height,groups=groups,image=False))
            measured.append(dict(cells=measured_cells,height=max(c['height'] for c in measured_cells)))
        needed=sum(row['height'] for row in measured)+gap*(len(measured)-1)
        if needed>available:
            continue
        # El espacio libre amplía la fila de la imagen, no los cuadros de texto.
        next(row for row in measured if any(c['image'] for c in row['cells']))['height']+=available-needed
        blocks={}; panels=[]; visual=None; y=.025*B
        for row in measured:
            x=.035*W
            for cell in row['cells']:
                if cell['image']:
                    visual=dict(x=x/W,y=y/B,width=cell['width']/W,height=row['height']/B)
                else:
                    cursor=y
                    for group in cell['groups']:
                        block_id=f"{group['field']}_fragment_{len(blocks)}"; fill,color=panel_colors(job,group['role'])
                        blocks[block_id]=dict(field=group['field'],start=group['start'],end=group['end'],
                            x=(x+pad)/W,y=(cursor+pad)/B,width=(cell['width']-2*pad)/W,height=group['height']/B,
                            max_font=group['size'],min_font=group['size'],bold=group['bold'],color=color)
                        panels.append(dict(x=x/W,y=cursor/B,width=cell['width']/W,height=(group['height']+2*pad)/B,
                            fields=[block_id],role=group['role'],fill=fill))
                        cursor+=group['height']+2*pad+gap
                x+=cell['width']+gap
            y+=row['height']+gap
        layout=dict(coordinate_space='normalized_canvas_body',footer_fraction=.1,blocks=blocks,panels=panels,
            visual_area=visual,protected_regions=[],background_mode='source_edge_gradient',layout_family='rag_multimodal',
            proposal_method='Percepción de referencias RAG y base con Qwen2.5-VL; retícula, grupos y énfasis propuestos por Qwen3, medidos por compositor.',
            method_warning='Plan multimodal automático; referencias históricas no confirman hechos actuales. Validación institucional pendiente.')
        validate_geometry(layout); validate_text_coverage(job,layout)
        shown=ImageOps.contain(image,(round(visual['width']*W),round(visual['height']*B)))
        fraction=shown.width*shown.height/(W*B)
        if fraction<.10:
            continue
        # Dividir una función en más bloques no debe inflar su puntuación.
        type_score=sum(sum(b['max_font']*(b['end']-b['start']) for b in blocks.values() if b['field']==field)/
                       len(job['texts'][field])/ratio for field in FIELDS if job['texts'].get(field))
        return layout,dict(layout_kind='rag_multimodal',packing_score=fraction*250+type_score,
            image_area_fraction=fraction,image_text_separated=True,model_grouping=True,body_panels=len(panels),font_scale=scale,
            reference_ids=plan.get('reference_ids',[]),dependency_separate=True)
    raise ValueError('El plan no cabe con tamaño de texto legible e imagen suficiente. Reducir filas o redistribuir columnas; no quitar texto.')
