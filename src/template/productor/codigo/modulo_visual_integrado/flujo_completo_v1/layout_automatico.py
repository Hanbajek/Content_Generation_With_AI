"""Ajuste medido sobre áreas de la imagen, sin coordenadas por tema ni texto truncado."""
import itertools
import math
import sys
import re
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageOps,ImageStat,ImageDraw
from common import PROJECT
sys.path.insert(0,str(PROJECT/'modulo_visual_integrado/composiciones_completas_v1'))
from componer import FIELDS,load_font,wrap_exact,validate_geometry,overlaps,color_metrics,pixel_box,luminance,footer_geometry
from paleta_editorial import panel_colors
from identidad import identity_geometry

@lru_cache(maxsize=128)
def font(size,bold): return load_font(size,bold)

def editorial_role(key):
    return {'titulo':'encabezado','subtitulo':'subencabezado','descripcion':'explicacion','informacion':'datos','cta':'accion'}[key]

def panel_contrast(job,role):
    colors=panel_colors(job,role)
    low,high=sorted(luminance(tuple(int(color[i:i+2],16) for i in (1,3,5))) for color in colors)
    return (high+.05)/(low+.05)

def balanced_panels_layout(job,image,assessment):
    """Medir contenido real: encabezado, introduccion, datos y accion opcional.

    Los creditos se reservan aparte. No crear cajas para contenido vacio ni
    hacer que una columna corta determine la altura de toda la composicion.
    """
    W,H=job['canvas']['width'],job['canvas']['height'];band,_,_=footer_geometry(job);B=H-band
    ratio=min(W,H)/1080;active=[k for k in FIELDS if (job['texts'].get(k) or '').strip()]
    choices=[]
    for scale in (1.,.9,.8):
        for kind in ('columns','stack'):
            blocks={};panels=[];gap=18*ratio;pad=12*ratio
            def measured(keys,width):
                runs=[]
                for key in keys:
                    size=round(dict(titulo=70,subtitulo=30,descripcion=31,informacion=29,cta=32)[key]*ratio*scale)
                    size=max(round(23*ratio),size)
                    f=font(size,key in ('titulo','cta'))
                    columns=key=='informacion' and W>=1280 and '\n' in job['texts'][key]
                    parts=job['texts'][key].split('\n') if columns else [job['texts'][key]]
                    width_inner=width-2*pad
                    if columns:width_inner=(width_inner-16*(len(parts)-1))/len(parts)
                    lines=[wrap_exact(text,f,width_inner) for text in parts]
                    if any(row is None for row in lines):raise ValueError('No cabe una palabra completa.')
                    a,d=f.getmetrics();height=(max(map(len,lines))-1)*(a+d+max(2,round(size*.12)))+a+d+2
                    runs.append((key,size,height,columns))
                return runs,sum(r[2] for r in runs)+max(0,len(runs)-1)*gap+2*pad
            def place(keys,x,y,width,role):
                runs,height=measured(keys,width);fill,color=panel_colors(job,role);cursor=y+pad
                for key,size,h,columns in runs:
                    blocks[key]=dict(x=(x+pad)/W,y=cursor/B,width=(width-2*pad)/W,height=h/B,max_font=size,min_font=size,color=color)
                    if columns:blocks[key]['paragraph_columns']=True
                    cursor+=h+gap
                panels.append(dict(x=x/W,y=y/B,width=width/W,height=height/B,fields=keys,role=role,fill=fill))
                return height
            try:
                left=.035*W;width=.93*W;top=.025*B
                head_h=place(['titulo'],left,top,width,'encabezado');main_top=top+head_h+gap
                bottom=.975*B
                for key,role in reversed([('informacion','datos'),('cta','accion')]):
                    if key not in active:continue
                    block_width=width if key=='informacion' else min(width,.70*W)
                    _,h=measured([key],block_width);bottom-=h
                    place([key],left,bottom,block_width,role);bottom-=gap
                intro=[k for k in ('subtitulo','descripcion') if k in active]
                def place_intro(x,y,w):
                    cursor=y
                    for key in intro:
                        cursor+=place([key],x,cursor,w,editorial_role(key))+gap
                    return cursor-y-gap if intro else 0
                if kind=='columns' and intro:
                    side=.37*W;intro_h=place_intro(.595*W,main_top,side)
                    if main_top+intro_h>bottom:continue
                    if intro_h<(bottom-main_top)*.45:continue
                    visual=dict(x=.035,y=main_top/B,width=.53,height=(bottom-main_top)/B)
                else:
                    if intro:main_top+=place_intro(left,main_top,width)+gap
                    visual=dict(x=.035,y=main_top/B,width=.93,height=(bottom-main_top)/B)
                if visual['height']<.22:continue
                layout=dict(coordinate_space='normalized_canvas_body',footer_fraction=.1,blocks=blocks,panels=panels,visual_area=visual,
                    background_mode='source_edge_gradient',
                    protected_regions=[],proposal_method='Cuadros por funcion: contenido, datos y accion; creditos inferiores independientes.',
                    method_warning='Paleta de trabajo del prototipo; la validacion institucional y la revision de diseno siguen pendientes.')
                validate_geometry(layout)
                shown=ImageOps.contain(image,(round(visual['width']*W),round(visual['height']*B)))
                fraction=shown.width*shown.height/(W*B)
                score=fraction*250+sum(b['max_font']/ratio for b in blocks.values())*2
                metrics=dict(packing_score=score,layout_kind='balanced_'+kind,image_area_fraction=fraction,
                    image_text_separated=True,body_panels=len(panels),dependency_separate=bool(job['texts'].get('dependencia')),
                    palette_policy='prototipo-segun-funcion-no-norma-oficial',regions_considered=2,layouts_measured=6)
                metrics['contrast_min_p10']=min(panel_contrast(job,p['role']) for p in panels)
                choices.append((score,layout,metrics))
            except ValueError:continue
    if not choices:raise ValueError('No cabe el contenido completo con imagen y creditos separados. Requiere otra distribucion o concision.')
    _,layout,metrics=max(choices,key=lambda row:row[0]);return layout,metrics

def adaptive_separated_layout(job,image,assessment):
    """Encabezado ancho y cuerpo medido; la imagen completa queda fuera del texto."""
    W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=footer_geometry(job);B=H-band;ratio=min(W,H)/1080
    active=[k for k in FIELDS if (job['texts'].get(k) or '').strip()]
    remaining=[k for k in active if k not in ('titulo','subtitulo')]
    preferred='stack' if W<=H*1.15 and image.width/image.height>=.9 else 'header_columns'
    for scale in (1.,.9,.8,.7):
        for kind in (preferred,'header_columns' if preferred=='stack' else 'stack'):
            blocks={};panels=[]
            def group(keys,x,y,width):
                cursor=y
                for key in keys:
                    size=round(dict(titulo=72,subtitulo=32,descripcion=32,informacion=29,cta=33)[key]*ratio*scale)
                    size=max(round(dict(titulo=36,subtitulo=23,descripcion=23,informacion=22,cta=25)[key]*ratio),size)
                    f=font(size,key in ('titulo','cta'));lines=wrap_exact(job['texts'][key],f,width-24*ratio)
                    if lines is None:raise ValueError('Palabra demasiado ancha.')
                    a,d=f.getmetrics();height=(len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+2
                    role=editorial_role(key);pad=max(5,round(9*ratio))
                    blocks[key]=dict(x=(x+12*ratio)/W,y=(cursor+pad)/B,width=(width-24*ratio)/W,height=height/B,
                        max_font=size,min_font=size,color='#ffffff' if role in ('encabezado','accion') else '#172338')
                    panels.append(dict(x=x/W,y=cursor/B,width=width/W,height=(height+2*pad)/B,fields=[key],role=role,
                        fill='#172338' if role in ('encabezado','accion') else '#ffffff'))
                    cursor+=height+2*pad+18*ratio
                return cursor
            try:
                head=group([k for k in active if k in ('titulo','subtitulo')],.035*W,.025*B,.93*W)
                if kind=='stack':
                    bottom=group(remaining,.035*W,head,.93*W)
                    visual=dict(x=.035,y=(bottom+12*ratio)/B,width=.93,height=.95-(bottom+12*ratio)/B)
                else:
                    bottom=group(remaining,.565*W,head,.40*W)
                    available=.95*B-head
                    height=min(available,.50*W*image.height/image.width)
                    visual=dict(x=.035,y=head/B,width=.50,height=height/B)
                if visual['height']<=.20 or bottom>.95*B:continue
                layout=dict(coordinate_space='normalized_canvas_body',footer_fraction=.1,blocks=blocks,panels=panels,
                    visual_area=visual,protected_regions=[],proposal_method='Encabezado completo y distribucion medida segun formato y proporcion de imagen.',
                    method_warning='Separacion geometrica sin cubrir la imagen; revision de diseno pendiente.',reference_plan=job.get('composition_plan',{}))
                validate_geometry(layout)
                return layout,dict(packing_score=sum(b['max_font']/ratio for b in blocks.values()),contrast_min_p10=1.05/(luminance((23,35,56))+.05),
                    image_text_separated=True,layout_kind=kind,regions_considered=2,layouts_measured=2)
            except ValueError:continue
    return separated_layout(job,image,assessment)

def abstract_background_allowed(job,assessment):
    source=job.get('datos_confirmados',{})
    style=str(source.get('estilo_visual') or '')
    evidence=' '.join(str(assessment.get(k) or '') for k in ('notes','visual_description'))
    requested=bool(re.search(r'abstract|geom[eé]tric',style,re.I))
    # Exigir evidencia de fondo abstracto y ninguna region protegida. Una omision
    # del VLM en una foto no habilita superposicion por si sola.
    abstract=bool(re.search(r'abstract|geometric|gradient',evidence,re.I))
    human_evidence=re.sub(r'\b(?:geometric|abstract|rounded)\s+figures?\b','',evidence,flags=re.I)
    people=bool(re.search(r'\b(?:persons?|people|man|men|woman|women|faces?|humans?|students?|figures?|personas?|rostros?)\b',human_evidence,re.I))
    return requested and abstract and not people and not assessment.get('protected_regions')


def separated_layout(job,image,assessment):
    """Medir disposiciones con toda la imagen fuera del texto, sin detectar personas."""
    W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=footer_geometry(job); body=H-band; ratio=min(W,H)/1080
    active=[k for k in FIELDS if job['texts'].get(k,'').strip()]
    desired=dict(titulo=58,subtitulo=32,descripcion=28,informacion=25,cta=34)
    minimum=dict(titulo=30,subtitulo=23,descripcion=22,informacion=21,cta=24)
    choices=[]
    # Alternativas generales; no coordenadas ajustadas a una imagen concreta.
    for split in (.50,.56,.62,.68,.74):
        choices.append(('stack',dict(x=.035,y=.02,width=.93,height=split-.04),
                        dict(x=.035,y=split+.015,width=.93,height=.97-split)))
    for split in (.50,.56,.62):
        choices.append(('columns',dict(x=.03,y=.02,width=split-.055,height=.96),
                        dict(x=split+.015,y=.02,width=.955-split,height=.96)))
    best=None
    for kind,editorial,visual in choices:
        tx,ty,tw,th=pixel_box(editorial,dict(x=0,y=0,width=W,height=body))
        for scale in (1.,.9,.8,.7,.6):
            blocks={}; cursor=10; groups=[]; previous=None; failed=False
            for key in active:
                role=editorial_role(key)
                if previous is not None: cursor+=max(8,round(16*ratio)) if role!=previous else max(4,round(7*ratio))
                size=max(round(minimum[key]*ratio),round(desired[key]*ratio*scale))
                f=font(size,key in ('titulo','cta')); lines=wrap_exact(job['texts'][key],f,tw-24)
                if lines is None: failed=True; break
                ascent,descent=f.getmetrics(); line_height=ascent+descent+max(2,round(size*.12))
                height=(len(lines)-1)*line_height+ascent+descent+1
                blocks[key]=dict(x=12/tw,y=cursor/th,width=(tw-24)/tw,height=height/th,
                                 max_font=size,min_font=size,color='#ffffff' if role in ('encabezado','accion') else '#172338')
                if groups and role==previous: groups[-1].append(key)
                else: groups.append([key])
                cursor+=height; previous=role
            if failed or cursor+10>th: continue
            panels=[]
            for group in groups:
                top=min(blocks[k]['y'] for k in group)-5/th
                bottom=max(blocks[k]['y']+blocks[k]['height'] for k in group)+5/th
                role=editorial_role(group[0])
                panels.append(dict(x=4/tw,y=top,width=(tw-8)/tw,height=bottom-top,fields=group,role=role,
                                   fill='#172338' if role in ('encabezado','accion') else '#ffffff'))
            layout=dict(coordinate_space='normalized_editorial_area',footer_fraction=.1,blocks=blocks,panels=panels,
                        protected_regions=[],editorial_area=editorial,visual_area=visual,
                        proposal_method='Busqueda medida de areas separadas: imagen completa sin superposicion editorial.',
                        method_warning='Imagen y texto separados geometricamente; deteccion de personas no necesaria. Revision editorial pendiente.',
                        reference_plan=job.get('composition_plan',{}))
            try: validate_geometry(layout)
            except ValueError: continue
            _,_,vw,vh=pixel_box(visual,dict(x=0,y=0,width=W,height=body))
            shown=ImageOps.contain(image,(vw,vh))
            image_fraction=shown.width*shown.height/(W*body)
            score=sum(b['max_font']/ratio for b in blocks.values())+image_fraction*80
            if best is None or score>best[0]:
                panel_contrast=(1.05)/(luminance((23,35,56))+.05)
                best=(score,layout,dict(packing_score=score,contrast_min_p10=panel_contrast,
                                       image_text_separated=True,layout_kind=kind,image_area_fraction=image_fraction,
                                       regions_considered=len(choices),layouts_measured=len(choices)*5))
    if best is None: raise ValueError('No cabe todo el contenido en un area separada sin reducirlo bajo el minimo legible.')
    return best[1],best[2]

def regions_for_image(image,assessment,panels=False):
    protected=assessment['protected_regions']; thumbnail=image.resize((64,64))
    boxes=[]
    def add(box,origin):
        x,y,w,h=(box[k] for k in ('x','y','width','height'))
        margin=.012
        box=dict(x=x+margin,y=y+margin,width=w-2*margin,height=h-2*margin)
        if min(box['width'],box['height'])<=.07: return
        if any(overlaps(box,p) for p in protected): return
        crop=thumbnail.crop((round(box['x']*64),round(box['y']*64),round((box['x']+box['width'])*64),round((box['y']+box['height'])*64)))
        variance=sum(ImageStat.Stat(crop).stddev)/3
        boxes.append((box,box['width']*box['height']-variance/1000,origin))
    for box in assessment['text_regions']: add(box,'vlm')
    # Buscar rectángulos uniformes derivados de esta imagen. No atribuirles
    # seguridad semántica absoluta: las zonas protegidas siguen siendo heurísticas.
    for w,h in itertools.product((.30,.40,.50,.60,.75,.90),(.22,.32,.45,.60,.75,.90)):
        for x in (.025,.125,.225,.325,.425,.525,.625):
            if x+w>.975: continue
            for y in (.025,.125,.225,.325,.425,.525,.625,.725):
                if y+h>.975: continue
                candidate=dict(x=x,y=y,width=w,height=h)
                if any(overlaps(candidate,p) for p in protected): continue
                stats=ImageStat.Stat(thumbnail.crop((round(x*64),round(y*64),round((x+w)*64),round((y+h)*64))))
                if panels or sum(stats.stddev)/3<24: add(candidate,'panel_region_search' if panels else 'uniform_region_search')
    boxes.sort(key=lambda row:row[1],reverse=True)
    chosen=[]
    for box,score,origin in boxes:
        if any(sum(abs(box[k]-other[k]) for k in ('x','y','width','height'))<.12 for other,_ in chosen): continue
        chosen.append((box,origin))
        if len(chosen)>=18: break
    return chosen

def propose_layout(job,image_path,assessment,allow_background_overlay=False):
    with Image.open(image_path) as im: image=im.convert('RGB')
    # La proteccion de toda la imagen evita omisiones de cuerpos/rostros del VLM.
    # Las cajas normalizadas del VLM siguen disponibles para el modo superpuesto.
    if job.get('composition_plan',{}).get('text_panels') and not abstract_background_allowed(job,assessment) and not allow_background_overlay:
        from layout_diverso import diverse_panels_layout
        return diverse_panels_layout(job,image,assessment,balanced_panels_layout)
    W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=footer_geometry(job); body=H-band
    contained=ImageOps.contain(image,(W,body),Image.Resampling.LANCZOS)
    transform=dict(x=(W-contained.width)//2,y=(body-contained.height)//2,width=contained.width,height=contained.height)
    background=Image.new('RGB',(W,H),'white'); background.paste(contained,(transform['x'],transform['y']))
    plan=job.get('composition_plan',{})
    panels=bool(plan.get('text_panels'))
    regions=regions_for_image(image,assessment,panels=panels)
    active=tuple(k for k in FIELDS if job['texts'].get(k,'').strip())
    if not active or active[0]!='titulo': raise ValueError('Falta el título.')
    # Escalar por el lado corto: usar solo el ancho sobredimensionaba las
    # fuentes horizontales, impidiendo layouts que sí caben y son legibles.
    ratio=min(W,H)/1080
    desired=dict(titulo=58,subtitulo=32,descripcion=28,informacion=25,cta=34)
    minimum=dict(titulo=30,subtitulo=23,descripcion=22,informacion=21,cta=24)
    @lru_cache(maxsize=2000)
    def pack(keys,index,scale):
        region=regions[index][0]; width=round(region['width']*contained.width); height=round(region['height']*contained.height)
        runs=[]
        for key in keys:
            size=max(round(minimum[key]*ratio),round(desired[key]*ratio*scale))
            f=font(size,key in ('titulo','cta')); lines=wrap_exact(job['texts'][key],f,width)
            if lines is None: return None
            ascent,descent=f.getmetrics(); line_height=ascent+descent+max(2,round(size*.12))
            h=(len(lines)-1)*line_height+ascent+descent
            runs.append((key,size,h))
        gaps=[max(8,round(contained.height*(.032 if panels and editorial_role(a[0])!=editorial_role(b[0]) else .012))) for a,b in zip(runs,runs[1:])]
        used=sum(r[2]+1 for r in runs)+sum(gaps)
        if used>height: return None
        y=region['y']; output={}
        for n,(key,size,h) in enumerate(runs):
            # Un píxel de holgura evita redondeos incompatibles con el compositor.
            output[key]=dict(x=region['x'],y=y,width=region['width'],height=(h+1)/contained.height,max_font=size,min_font=size)
            y+=(h+1+(gaps[n] if n<len(gaps) else 0))/contained.height
        return output
    best=None; tested=0
    # Uno o dos rectángulos utilizables; se conserva el orden editorial dentro de cada uno.
    allocations=[((active,i),) for i in range(len(regions))]
    for i,j in itertools.permutations(range(len(regions)),2):
        if overlaps(regions[i][0],regions[j][0]): continue
        for split in range(1,len(active)): allocations.append(((active[:split],i),(active[split:],j)))
    color_cache={}
    for allocation in allocations:
        for scale in (1.,.85,.70,.55,.40):
            blocks={}; failed=False
            for keys,index in allocation:
                result=pack(keys,index,scale)
                if result is None: failed=True; break
                blocks.update(result)
            if failed: continue
            layout=dict(coordinate_space='normalized_source_image',footer_fraction=.1,blocks=blocks,protected_regions=assessment['protected_regions'],background_mode='source_edge_gradient',
                        proposal_method='Qwen2.5-VL sobre la base + búsqueda de superficies uniformes + ajuste con métricas de Ancízar.',
                        method_warning='Selección, regiones y cajas automáticas: VLM y búsqueda de superficies son heurísticas; la revisión del diseñador sigue pendiente.')
            if panels:
                layout['panels']=[]
                for keys,index in allocation:
                    for role,group in itertools.groupby(keys,key=editorial_role):
                        members=list(group); children=[blocks[key] for key in members]; padding=.008
                        x=max(0,min(b['x'] for b in children)-padding); y=max(0,min(b['y'] for b in children)-padding)
                        right=min(1,max(b['x']+b['width'] for b in children)+padding)
                        bottom=min(1,max(b['y']+b['height'] for b in children)+padding)
                        layout['panels'].append(dict(x=x,y=y,width=right-x,height=bottom-y,fill=panel_colors(job,role)[0],fields=members,role=role))
                layout['reference_plan']=plan
            try: validate_geometry(layout)
            except ValueError: continue
            contrasts=[]
            surface=background
            if panels:
                surface=background.copy(); painter=ImageDraw.Draw(surface)
                for panel in layout['panels']:
                    x,y,w,h=pixel_box(panel,transform)
                    painter.rectangle((x,y,x+w-1,y+h-1),fill=panel['fill'])
            for key,box in blocks.items():
                px=pixel_box(box,transform); cache_key=(key,*px)
                if cache_key not in color_cache:
                    options=[(color_metrics(surface,px,rgb)['contrast_p10'],color) for rgb,color in [((23,35,56),'#172338'),((255,255,255),'#ffffff'),((0,0,0),'#000000')]]
                    color_cache[cache_key]=max(options)
                contrast,color=color_cache[cache_key]; box['color']=color; contrasts.append(contrast)
            tested+=1
            if min(contrasts)<4.5: continue
            score=sum(b['max_font']/ratio for b in blocks.values())+min(contrasts)*2-len(allocation)*4
            if panels:
                centers=[(regions[index][0]['x']+regions[index][0]['width']/2,regions[index][0]['y']+regions[index][0]['height']/2) for _,index in allocation]
                preferred=plan.get('preferred_text_position','top')
                preference=sum({'top':1-cy,'bottom':cy,'left':1-cx,'right':cx}.get(preferred,.5) for cx,cy in centers)/len(centers)
                score+=preference*12
            if best is None or score>best[0]:
                best=(score,layout,dict(contrast_min_p10=min(contrasts),packing_score=score,regions_used=[dict(box=regions[index][0],origin=regions[index][1]) for _,index in allocation]))
    if best is None: raise ValueError(f'No se encontró un layout legible sin truncar ni invadir zonas protegidas. Áreas candidatas: {len(regions)}, layouts medidos: {tested}.')
    best[2].update(regions_considered=len(regions),layouts_measured=tested)
    return best[1],best[2]
