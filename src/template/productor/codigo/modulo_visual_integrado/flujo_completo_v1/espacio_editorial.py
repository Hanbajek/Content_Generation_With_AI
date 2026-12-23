"""Medir espacio tipografico, relaciones entre bloques y reserva institucional.

No cuenta adornos como contenido para inflar la cobertura. Las huellas son
rectangulos de lineas medidas con la fuente real, no segmentacion de glifos.
"""
import math
from functools import lru_cache
from componer import load_font,wrap_exact,footer_geometry


@lru_cache(maxsize=256)
def measured_font(size,bold):return load_font(size,bold)


def grid_metrics(boxes,n=32):
    used=[[False]*n for _ in range(n)]
    for b in boxes:
        for y in range(max(0,math.ceil(b['y']*n-.5)),min(n,math.ceil((b['y']+b['height'])*n-.5))):
            for x in range(max(0,math.ceil(b['x']*n-.5)),min(n,math.ceil((b['x']+b['width'])*n-.5))):used[y][x]=True
    heights=[0]*n;largest=0
    for row in used:
        heights=[0 if v else heights[i]+1 for i,v in enumerate(row)];stack=[]
        for x,h in enumerate(heights+[0]):
            start=x
            while stack and stack[-1][1]>h:
                left,tall=stack.pop();largest=max(largest,tall*(x-left));start=left
            if not stack or stack[-1][1]<h:stack.append((start,h))
    return dict(free_fraction=1-sum(sum(row) for row in used)/(n*n),largest_empty_rectangle_fraction=largest/(n*n),resolution=n)


def line_footprints(job,layout):
    W=job['canvas']['width'];H=job['canvas']['height'];band,_,_=footer_geometry(job,layout.get('footer_fraction',.1));B=H-band
    footprints=[]
    for key,b in layout['blocks'].items():
        field=b['field'];text=job['texts'][field][b.get('start',0):b.get('end',len(job['texts'][field]))].strip()
        size=b['max_font'];font=measured_font(size,b.get('bold',False));lines=wrap_exact(text,font,b['width']*W)
        if lines is None:raise ValueError('No puede medirse el texto completo: '+key)
        a,d=font.getmetrics();step=a+d+max(2,round(size*.12))
        for i,line in enumerate(lines):
            if line:footprints.append(dict(block_id=key,field=field,x=b['x'],y=b['y']+i*step/B,
                width=font.getlength(line)/W,height=(a+d)/B))
    return footprints


def reading_order(job,layout):
    order=layout.get('reading_order',list(layout['blocks']))
    if len(order)!=len(set(order)) or set(order)!=set(layout['blocks']):raise ValueError('Orden de lectura incompleto o duplicado.')
    for field in job['texts']:
        starts=[layout['blocks'][key].get('start',0) for key in order if layout['blocks'][key]['field']==field]
        if starts!=sorted(starts):raise ValueError('El orden de lectura altera la continuidad de '+field)
    return order


def body_readability(job,blocks):
    """Preferencia de lectura medida, no limite de rechazo ni norma oficial."""
    W=job['canvas']['width'];rows=[];penalty=0.
    for key,b in blocks.items():
        if b['field']!='descripcion':continue
        text=job['texts']['descripcion'][b.get('start',0):b.get('end',len(job['texts']['descripcion']))].strip()
        font=measured_font(b['max_font'],b.get('bold',False))
        lines=wrap_exact(text,font,b['width']*W)
        reference=wrap_exact(text,font,W*.55)
        if not lines or not reference:continue
        # No penalizar una frase corta ni exigir que distintos cuerpos se unan.
        average=sum(len(line) for line in lines[:-1])/max(1,len(lines)-1)
        excess=max(0,len(lines)-len(reference)-2)
        cost=min(75.,excess*3+max(0,24-average)*min(1.,len(text)/160)*1.5) if len(lines)>3 else 0.
        penalty+=cost
        rows.append(dict(block_id=key,line_count=len(lines),reference_lines=len(reference),
                         average_characters_before_last_line=average,penalty=cost))
    return dict(penalty=penalty,blocks=rows,scope='Preferencia operativa: evitar columnas innecesariamente fragmentadas sin truncar ni unir funciones.')


def evaluate_space(job,layout):
    W,H=job['canvas']['width'],job['canvas']['height'];band,identity,credit=footer_geometry(job,layout.get('footer_fraction',.1));B=H-band
    lines=line_footprints(job,layout);order=reading_order(job,layout)
    structural=grid_metrics([layout['visual_area'],*layout['panels']])
    content=grid_metrics([layout['visual_area'],*lines])
    panels=[];interior_penalty=0
    for panel in layout['panels']:
        members=[line for line in lines if line['block_id'] in panel['fields']]
        area=panel['width']*panel['height'];occupied=sum(b['width']*b['height'] for b in members)
        ratio=min(1.,occupied/max(area,1e-9))
        panels.append(dict(fields=panel['fields'],line_footprint_fraction=ratio,area_fraction=area,transparent=panel.get('transparent',False)))
        interior_penalty+=max(0,.32-ratio)*area*100
    links=[];gap_penalty=0
    for field in ('titulo','subtitulo','descripcion','informacion','cta'):
        keys=[k for k in order if layout['blocks'][k]['field']==field]
        for a,b in zip(keys,keys[1:]):
            p,q=layout['blocks'][a],layout['blocks'][b]
            dx=max(0,p['x']-q['x']-q['width'],q['x']-p['x']-p['width'])*W
            dy=max(0,p['y']-q['y']-q['height'],q['y']-p['y']-p['height'])*B
            distance=math.hypot(dx,dy)/min(W,B)
            links.append(dict(field=field,from_block=a,to_block=b,gap_normalized=distance,
                source_contiguous=p.get('end')==q.get('start')))
            gap_penalty+=max(0,distance-.22)*35
    reserved=[]
    if identity:
        x,y,w,h=identity['clear_space_box_px'];reserved.append(dict(x=x/W,y=(y-B)/band,width=w/W,height=h/band,kind='identifier_clear_space'))
    if credit:
        x,y,w,h=credit['box_px'];reserved.append(dict(x=x/W,y=(y-B)/band,width=w/W,height=h/band,kind='dependency_panel'))
    footer=grid_metrics(reserved)
    footer.update(height_pixels=band,protected_regions=reserved,
        available_nonprotected_fraction=footer.pop('free_fraction'),
        policy='Espacio disponible no significa espacio obligatorio de relleno; no invadir las reservas.')
    end=max(b['y']+b['height'] for b in [layout['visual_area'],*layout['blocks'].values()])
    footer['body_to_footer_gap_fraction']=max(0,1-end)
    body=body_readability(job,layout['blocks'])
    penalty=interior_penalty+gap_penalty+max(0,footer['body_to_footer_gap_fraction']-.10)*40+body['penalty']
    return dict(version='measured-editorial-space-v1',reading_order=order,line_footprints=lines,
        structural=structural,content=content,panel_interiors=panels,related_block_gaps=links,footer=footer,
        body_readability=body,ranking_penalty=penalty,scope='Heuristicas de distribucion; no certifican creatividad ni accesibilidad institucional.')


def diagnostic_svg(job,layout,report):
    W,H=job['canvas']['width'],job['canvas']['height'];B=H-report['footer']['height_pixels']
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="100%" height="100%" fill="white"/>']
    def box(b,color,base=B,offset=0):
        return f'<rect x="{b["x"]*W}" y="{offset+b["y"]*base}" width="{b["width"]*W}" height="{b["height"]*base}" fill="{color}" fill-opacity=".18" stroke="{color}"/>'
    svg.append(box(layout['visual_area'],'#315b84'))
    for p in layout['panels']:svg.append(box(p,'#d28618'))
    for b in report['line_footprints']:svg.append(box(b,'#158651'))
    for b in report['footer']['protected_regions']:svg.append(box(b,'#b33442',H-B,B))
    svg.append('<text x="18" y="22" font-family="sans-serif" font-size="17">Diagnostico: azul escena; naranja panel; verde linea; rojo reserva institucional.</text></svg>')
    return ''.join(svg)
