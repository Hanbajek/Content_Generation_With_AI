"""Distribución medida por contenido: imagen íntegra y superficies libres adaptativas.

No hay coordenadas por tema: se exploran proporciones, anclajes y particiones
del contenido y se evalúa el espacio real ocupado, incluido el de la imagen.
"""
import heapq
import itertools
import math
from functools import lru_cache
from PIL import ImageOps
import sys
from common import PROJECT
sys.path.insert(0,str(PROJECT/'modulo_visual_integrado/composiciones_completas_v1'))
from componer import load_font,wrap_exact,footer_geometry,validate_geometry,validate_text_coverage,FIELDS
from paleta_editorial import panel_colors

ROLES=dict(titulo='encabezado',subtitulo='subencabezado',descripcion='explicacion',informacion='datos',cta='accion')


@lru_cache(maxsize=256)
def font(size,bold):return load_font(size,bold)


def title_readability(job,blocks):
    """Comparar los saltos medidos con un ancho de referencia, sin acortar texto.

    Penalización operativa para el buscador, no una regla de identidad ni un
    número fijo de líneas: el nombre largo puede ocupar las que necesite.
    """
    W=job['canvas']['width'];title=[b for b in blocks.values() if b['field']=='titulo']
    lines=0
    for block in title:
        text=job['texts']['titulo'][block['start']:block['end']].strip()
        wrapped=wrap_exact(text,font(block['max_font'],block['bold']),block['width']*W)
        if wrapped is None:return dict(penalty=1000,line_count=0,reference_lines=0)
        lines+=len(wrapped)
    size=max(b['max_font'] for b in title)
    reference=wrap_exact(job['texts']['titulo'],font(size,True),W*.62)
    expected=len(reference) if reference else lines
    excess=max(0,lines-expected-1)
    return dict(penalty=excess*45,line_count=lines,reference_lines=expected,
                extra_lines=excess,scope='Heurística de lectura medida; no certifica atractivo visual.')


def largest_empty_fraction(layout,resolution=48):
    """Mayor rectángulo vacío sobre imagen REAL y paneles, no sobre su celda."""
    occupied=[[False]*resolution for _ in range(resolution)]
    for box in [layout['visual_area'],*layout['panels']]:
        # Marcar solo celdas cuyo centro cae dentro del objeto, sin engordarlo.
        for y in range(resolution):
            if not box['y']<=(y+.5)/resolution<box['y']+box['height']:continue
            for x in range(resolution):
                if box['x']<=(x+.5)/resolution<box['x']+box['width']:occupied[y][x]=True
    heights=[0]*resolution;best=0
    for row in occupied:
        heights=[0 if used else heights[x]+1 for x,used in enumerate(row)]
        stack=[]
        for x,height in enumerate(heights+[0]):
            start=x
            while stack and stack[-1][1]>height:
                begin,h=stack.pop();best=max(best,h*(x-begin));start=begin
            if not stack or stack[-1][1]<height:stack.append((start,height))
    return best/(resolution*resolution)


def recent_anchor_history(root,limit=12):
    from pathlib import Path
    from common import read
    root=Path(root);found=[]
    for path in root.parent.glob('*/estado.json'):
        if path.parent==root:continue
        try:
            state=read(path)
            if not isinstance(state,dict):continue
            selected=state.get('selected')
            if not isinstance(selected,dict):continue
            metrics=selected.get('layout_metrics')
            if not isinstance(metrics,dict):continue
            anchor=metrics.get('image_anchor')
            if state.get('status')=='completed_draft' and anchor:found.append((path.stat().st_mtime,anchor))
        except (OSError,ValueError,TypeError):continue
    return [anchor for _,anchor in sorted(found)[-limit:]]


def semantic_containers(job,plan=None):
    """Conservar los grupos del modelo; título y logística tienen panel común."""
    from plan_composicion import text_units
    units=text_units(job);by_id={u['id']:u for u in units};groups=[]
    if plan:
        for row in plan['rows']:
            for cell in row['cells']:
                for group in cell.get('groups',[]):
                    parts=[by_id[i] for i in group['unit_ids']]
                    if len({p['field'] for p in parts})!=1 or any(a['end']!=b['start'] for a,b in zip(parts,parts[1:])):
                        raise ValueError('Un grupo mezcla funciones o unidades no contiguas.')
                    field=parts[0]['field']
                    groups.append(dict(field=field,start=parts[0]['start'],end=parts[-1]['end'],
                        emphasis=group.get('emphasis','normal'),role=group.get('color_role',ROLES[field]),
                        **{k:group[k] for k in ('surface','region') if k in group}))
    else:
        for field in FIELDS:
            parts=[u for u in units if u['field']==field]
            if not parts:continue
            batches=[[part] for part in parts] if field=='descripcion' else [parts]
            for batch in batches:
                groups.append(dict(field=field,start=batch[0]['start'],end=batch[-1]['end'],
                    emphasis='display' if field=='titulo' else 'normal',role=ROLES[field]))
    if job.get('shared_design',{}).get('version')=='shared-design-v3':
        from distribucion_flexible import flexible_containers
        return flexible_containers(job,groups)
    containers=[]
    for field in FIELDS:
        children=sorted((g for g in groups if g['field']==field),key=lambda g:g['start'])
        # Fuente y cobertura se vuelven a comprobar al finalizar el layout.
        if (field in ('titulo','informacion') or (field=='descripcion' and job.get('editorial_style')=='paper_editorial_v1' and not plan)) and children:
            merged=[]
            for group in children:
                same_style=merged and merged[-1]['emphasis']==group['emphasis']
                # En titulo, normal y strong se renderizan ambos en negrita y al mismo tamano.
                # No insertar un salto de linea artificial por etiquetas de estilo equivalentes.
                if field=='titulo' and job.get('shared_design',{}).get('version')=='shared-design-v2' and merged and {merged[-1]['emphasis'],group['emphasis']}<= {'normal','strong'}:
                    same_style=True
                if field!='descripcion' and merged and merged[-1]['end']==group['start'] and same_style and merged[-1]['role']==group['role']:
                    merged[-1]=dict(merged[-1],end=group['end'])
                else:merged.append(dict(group))
            containers.append(dict(field=field,groups=merged,role=ROLES[field]))
        else:
            containers.extend(dict(field=field,groups=[group],role=group['role']) for group in children)
    if not containers or containers[0]['field']!='titulo':raise ValueError('Falta un título completo.')
    return containers


def optimize_composition(job,image,plan=None):
    W,H=job['canvas']['width'],job['canvas']['height'];band,_,_=footer_geometry(job);B=H-band
    ratio=min(W,H)/1080;mx=.035*W;my=.025*B;gap=18*ratio;pad=12*ratio
    containers=semantic_containers(job,plan);aspect=image.width/image.height
    policy=job.get('design_quality',{})
    minimum_image=float(policy.get('minimum_image_fraction',.25))
    minimum_coverage=float(policy.get('minimum_coverage',.58))
    maximum_empty=float(policy.get('maximum_empty_rectangle',.18))
    history=job.get('composition_plan',{}).get('optimized_anchor_history',[])
    intent=(plan or {}).get('design_intent',{})
    target=.48 if intent.get('image_weight')=='dominant' else max(.34,min(.48,.56-len(job['texts'].get('descripcion',''))*.0005))
    @lru_cache(maxsize=6000)
    def measure(index,width,scale):
        container=containers[index];parts=[];cursor=pad
        fill,color=panel_colors(job,container['role'])
        if container.get('surface','inherit')!='inherit':
            shared=job['shared_design'];role=container['role']
            styled=dict(job,shared_design=dict(shared,surfaces=dict(shared['surfaces'],**{role:container['surface']})))
            fill,color=panel_colors(styled,role)
        for group in container['groups']:
            field=group['field'];text=job['texts'][field][group['start']:group['end']].strip()
            size=round(dict(titulo=66,subtitulo=31,descripcion=30,informacion=28,cta=31)[field]*ratio*scale*
                dict(normal=1,strong=1,lead=1.1,display=1.18)[group['emphasis']])
            bold=field in ('titulo','cta') or group['emphasis'] in ('strong','display')
            if job.get('editorial_style')=='paper_editorial_v1':
                if field in ('titulo','subtitulo','descripcion'):color=panel_colors(job,'encabezado')[0]
                if field=='descripcion' and group['start']==0 and len(text)<=60:bold=True
            minimum=round((42 if field=='titulo' else 24)*ratio)
            f=font(size,bold);lines=wrap_exact(text,f,width-2*pad)
            keep_lines=job.get('editorial_style')=='paper_editorial_v1' and field=='informacion'
            while (lines is None or (keep_lines and any(f.getlength(line)>width-2*pad for line in text.split('\n')))) and size>minimum:
                size-=1;f=font(size,bold);lines=wrap_exact(text,f,width-2*pad)
            if lines is None:return None
            if keep_lines and any(f.getlength(line)>width-2*pad for line in text.split('\n')):return None
            a,d=f.getmetrics();h=(len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+2
            parts.append(dict(group,offset=cursor,height=h,size=size,bold=bold,color=color))
            cursor+=h+6*ratio
        return dict(height=cursor-6*ratio+pad,parts=parts,fill=fill,role=container['role'])
    shortlist=[];serial=0;tested=0
    for fraction in (.27,.31,.35,.39,.43,.47,.51,.55):
        if fraction<minimum_image:continue
        h=math.sqrt(fraction*W*B/aspect);w=h*aspect
        if w>W-2*mx or h>B-2*my:continue
        for scale in (1.,.9,.8):
            header=measure(0,round(W-2*mx),scale)
            if not header:continue
            ys={round(my),round(my+header['height']+gap),round((B-h)/2),round(B-my-h)}
            for anchor,x in [('left',mx),('center',(W-w)/2),('right',W-mx-w)]:
                for y in sorted(ys):
                    if y<my-1 or y+h>B-my+1:continue
                    cells=[]
                    candidates=[(mx,my,W-2*mx,y-my-gap),
                        (mx,y,x-mx-gap,h),(x+w+gap,y,W-mx-x-w-gap,h),
                        (mx,y+h+gap,W-2*mx,B-my-y-h-gap)]
                    for cx,cy,cw,ch in candidates:
                        if cw>=W*.19 and ch>=24*ratio:cells.append((cx,cy,cw,ch))
                    if not cells:continue
                    n=len(containers)
                    from distribucion_flexible import packing_options
                    for cells,cuts in packing_options(cells,n,job,W,B):
                        bounds=(0,*cuts,n);packed=[];valid=True
                        for cell,start,end in zip(cells,bounds,bounds[1:]):
                            runs=[measure(index,round(cell[2]),scale) for index in range(start,end)]
                            if any(r is None for r in runs):valid=False;break
                            height=sum(r['height'] for r in runs)+max(0,len(runs)-1)*gap
                            if height>cell[3]:valid=False;break
                            packed.append((cell,start,runs))
                        if not valid:continue
                        blocks={};panels=[]
                        for (cx,cy,cw,ch),start,runs in packed:
                            cursor=cy
                            for index,run in enumerate(runs,start):
                                members=[]
                                for part in run['parts']:
                                    key=f"{part['field']}_fragment_{len(blocks)}";members.append(key)
                                    blocks[key]=dict(field=part['field'],start=part['start'],end=part['end'],
                                        x=(cx+pad)/W,y=(cursor+part['offset'])/B,width=(cw-2*pad)/W,height=part['height']/B,
                                        max_font=part['size'],min_font=part['size'],bold=part['bold'],color=part['color'])
                                    if job.get('shared_design',{}).get('version')=='shared-design-v3':
                                        blocks[key]['assigned_region']='upper' if cy+ch<=y else 'lower' if cy>=y+h else 'lateral'
                                        blocks[key]['requested_region']=part.get('region','auto')
                                panels.append(dict(x=cx/W,y=cursor/B,width=cw/W,height=run['height']/B,
                                    fields=members,role=run['role'],fill=run['fill'],
                                    transparent=(job['shared_design']['surfaces'][run['role']]=='none') if job.get('shared_design') else
                                        job.get('editorial_style')=='paper_editorial_v1' and containers[index]['field'] in ('titulo','subtitulo','descripcion')))
                                if containers[index].get('surface','inherit')!='inherit':
                                    panels[-1]['transparent']=containers[index]['surface']=='none'
                                cursor+=run['height']+gap
                        coverage=fraction+sum(p['width']*p['height'] for p in panels)
                        if coverage<minimum_coverage:continue
                        title=[b['max_font'] for b in blocks.values() if b['field']=='titulo']
                        body=[b['max_font'] for b in blocks.values() if b['field']=='descripcion']
                        if body and min(title)<max(body)*1.35:continue
                        preference=8 if intent.get('image_position')==anchor else 0
                        score=fraction*150-abs(fraction-target)*300+coverage*80+scale*50-history[-2:].count(anchor)*25+preference
                        readability=title_readability(job,blocks)
                        score-=readability['penalty']
                        from espacio_editorial import body_readability
                        score-=body_readability(job,blocks)['penalty']
                        layout=dict(coordinate_space='normalized_canvas_body',footer_fraction=.1,blocks=blocks,panels=panels,
                            visual_area=dict(x=x/W,y=y/B,width=w/W,height=h/B),protected_regions=[],background_mode='editorial_paper_gradient' if job.get('editorial_style')=='paper_editorial_v1' else 'source_edge_gradient',
                            layout_family='adaptive_content_optimization',
                            proposal_method='Grupos y énfasis del modelo; búsqueda automática de proporciones y zonas libres según contenido e imagen.',
                            method_warning='Umbrales de diseño del prototipo, no dimensiones ni aval institucional oficiales.')
                        if job.get('shared_design',{}).get('version')=='shared-design-v3':
                            layout['reading_order']=list(blocks)
                            layout['composition_choices']=job['shared_design']['composition']
                            score-=sum(12 for b in blocks.values() if b['requested_region'] not in ('auto',b['assigned_region']))
                        serial+=1;tested+=1
                        item=(score,serial,layout,dict(image_area_fraction=fraction,coverage_fraction=coverage,image_anchor=anchor,font_scale=scale,title_readability=readability))
                        if len(shortlist)<100:heapq.heappush(shortlist,item)
                        elif score>shortlist[0][0]:heapq.heapreplace(shortlist,item)
    best=None;ranked=[]
    for score,_,layout,metrics in shortlist:
        validate_geometry(layout);validate_text_coverage(job,layout)
        empty=largest_empty_fraction(layout)
        if empty>maximum_empty:continue
        rhythm=job.get('shared_design',{}).get('spatial_rhythm')
        score-=empty*(350 if rhythm=='compact' else 250)
        if rhythm:
            occupied=[layout['visual_area'],*layout['panels']]
            top=min(b['y'] for b in occupied);bottom=1-max(b['y']+b['height'] for b in occupied)
            score-=abs(top-bottom)*80
            if rhythm=='compact':score-=(top+bottom)*120
            metrics['outer_spacing']=dict(top=top,bottom=bottom,rhythm=rhythm)
        if job.get('shared_design',{}).get('version')=='shared-design-v3':
            from espacio_editorial import evaluate_space
            spaces=evaluate_space(job,layout);score-=spaces['ranking_penalty']-spaces.get('body_readability',{}).get('penalty',0)
            metrics['space_evaluation']=spaces
            metrics['unmet_region_preferences']=[k for k,b in layout['blocks'].items() if b['requested_region'] not in ('auto',b['assigned_region'])]
        ranked.append((score,layout,dict(metrics,largest_empty_rectangle_fraction=empty)))
        if best is None or score>best[0]:
            metrics.update(layout_kind='adaptive_content_optimization',packing_score=score,largest_empty_rectangle_fraction=empty,
                image_text_separated=True,model_grouping=bool(plan),body_panels=len(layout['panels']),dependency_separate=True,
                layouts_measured=tested,design_quality_pass=True,geometry_optimized=True,
                quality_thresholds=dict(minimum_image_fraction=minimum_image,minimum_coverage=minimum_coverage,maximum_empty_rectangle=maximum_empty))
            best=(score,layout,metrics)
    if best is None:raise ValueError('No hay composición que cumpla los umbrales de imagen, espacio y legibilidad. Replanificar o revisar la extensión del contenido; no exportar como diseño satisfactorio.')
    if job.get('shared_design',{}).get('version') in ('shared-design-v2','shared-design-v3'):
        alternatives=[];seen=set()
        for score,layout,metrics in sorted(ranked,key=lambda row:row[0],reverse=True):
            key=tuple(round(layout['visual_area'][k],4) for k in ('x','y','width','height'))
            if key in seen:continue
            seen.add(key)
            alternatives.append(dict(score=score,image_region=layout['visual_area'],image_anchor=metrics['image_anchor'],
                empty_fraction=metrics['largest_empty_rectangle_fraction'],outer_spacing=metrics.get('outer_spacing')))
            if len(alternatives)==3:break
        best[2]['geometry_alternatives']=alternatives
    return best[1],best[2]
