"""Capas editoriales ligadas a regiones medidas, sin posiciones aleatorias."""
import math
from PIL import Image,ImageDraw

SHAPES=('curves','rings','dots','diagonal_shapes','organic_blob','rays')
ANCHORS=('title','scene','body','logistics','open_space')


def validate_layers(value):
    bg=value['background']
    if bg['treatment'] not in ('solid','linear_gradient','radial_glow') or bg['direction'] not in ('horizontal','vertical','diagonal'):
        raise ValueError('Tratamiento de fondo desconocido.')
    if bg['tint'] not in ('secondary','accent') or bg['strength'] not in (.08,.16,.28):raise ValueError('Tinte de fondo invalido.')
    if value['spatial_rhythm'] not in ('compact','balanced','airy'):raise ValueError('Ritmo desconocido.')
    if len(value['ornaments'])>(4 if 'composition' in value else 3):raise ValueError('Demasiadas capas ornamentales.')
    for layer in value['ornaments']:
        if layer['shape'] not in SHAPES or layer['anchor'] not in ANCHORS or layer['function'] not in ('connector','frame','accent','texture'):
            raise ValueError('Capa ornamental sin funcion o anclaje valido.')
        if layer['function']=='connector' and layer['shape'] not in ('curves','diagonal_shapes'):
            raise ValueError('Un conector debe usar curves o diagonal_shapes para respetar su forma entre regiones.')
        if layer['scale'] not in ('small','medium','large') or layer['color'] not in ('primary','secondary','accent') or layer['opacity'] not in (.08,.16,.28,.45):
            raise ValueError('Estilo ornamental invalido.')


def union(boxes):
    x=min(b['x'] for b in boxes);y=min(b['y'] for b in boxes)
    return dict(x=x,y=y,width=max(b['x']+b['width'] for b in boxes)-x,height=max(b['y']+b['height'] for b in boxes)-y)


def open_space(layout,n=24):
    boxes=[layout['visual_area'],*layout['panels']];heights=[0]*n;best=(0,0,0,1,1)
    for row in range(n):
        for col in range(n):
            x=(col+.5)/n;y=(row+.5)/n
            used=any(b['x']<=x<=b['x']+b['width'] and b['y']<=y<=b['y']+b['height'] for b in boxes)
            heights[col]=0 if used else heights[col]+1
        stack=[]
        for col,h in enumerate(heights+[0]):
            start=col
            while stack and stack[-1][1]>h:
                left,tall=stack.pop();score=tall*(col-left)
                if score>best[0]:best=(score,left,row+1-tall,col-left,tall)
                start=left
            if not stack or stack[-1][1]<h:stack.append((start,h))
    _,x,y,w,h=best
    return dict(x=x/n,y=y/n,width=w/n,height=h/n)


def anchor_box(layout,anchor):
    if anchor=='scene':return layout['visual_area']
    if anchor=='open_space':return open_space(layout)
    field=dict(title='titulo',body='descripcion',logistics='informacion')[anchor]
    boxes=[b for b in layout['blocks'].values() if b['field']==field]
    return union(boxes) if boxes else layout['visual_area']


def rgb(color):return tuple(int(color[i:i+2],16) for i in (1,3,5))
def hexcolor(color):return '#'+''.join(f'{round(c):02x}' for c in color)
def center(box):return box['x']+box['width']/2,box['y']+box['height']/2


def primitives(artifact,W,H):
    """Resolver anclajes semanticos a figuras reproducibles antes de dibujar."""
    nodes=[]
    for index,layer in enumerate(artifact['ornaments']):
        box=anchor_box(artifact['layout'],layer['anchor']);cx,cy=center(box)
        scale=dict(small=.055,medium=.14,large=.27)[layer['scale']]*min(W,H)
        x=cx*W;y=cy*H;kind=layer['function'];shape=layer['shape']
        # El acento acompaña el borde de la region; el marco sale detras de ella.
        if kind in ('accent','frame'):x=box['x']*W;y=(box['y']+.12*box['height'])*H
        common=dict(layer=index,color=artifact['palette'][layer['color']],opacity=layer['opacity'],
            function=kind,anchor=layer['anchor'],anchor_box=box)
        if kind=='connector':
            other=anchor_box(artifact['layout'],'scene' if layer['anchor']!='scene' else 'title')
            ox,oy=center(other);gap=.006
            clamp=lambda v,lo,hi:max(lo,min(hi,v))
            # Extremos FUERA de las regiones, para que el conector no quede oculto
            # debajo del panel o de la imagen. Las curvas recorren el espacio entre ambas.
            if box['y']+box['height']<=other['y']:
                start=(clamp(ox,box['x'],box['x']+box['width'])*W,(box['y']+box['height']+gap)*H)
                end=(ox*W,(other['y']-gap)*H);mid=(start[1]+end[1])/2
                points=[start,(start[0]+scale,mid),(end[0]-scale,mid),end]
            elif other['y']+other['height']<=box['y']:
                start=(cx*W,(box['y']-gap)*H);end=(clamp(cx,other['x'],other['x']+other['width'])*W,(other['y']+other['height']+gap)*H)
                mid=(start[1]+end[1])/2;points=[start,(start[0]+scale,mid),(end[0]-scale,mid),end]
            else:
                left=box['x']<other['x']
                start=((box['x']+box['width']+gap if left else box['x']-gap)*W,cy*H)
                end=((other['x']-gap if left else other['x']+other['width']+gap)*W,clamp(cy,other['y'],other['y']+other['height'])*H)
                mid=(start[0]+end[0])/2;points=[start,(mid,start[1]+scale),(mid,end[1]-scale),end]
            x,y=points[0]
            if shape=='curves':nodes.append(dict(common,type='curve',points=points,width=max(3,scale*.10)))
            else:
                dx=end[0]-x;dy=end[1]-y;length=max(1,math.hypot(dx,dy));nx=-dy/length*scale*.12;ny=dx/length*scale*.12
                nodes.append(dict(common,type='polygon',points=[(x+nx,y+ny),(end[0]+nx,end[1]+ny),(end[0]-nx,end[1]-ny),(x-nx,y-ny)]))
        elif shape=='curves':
            for k in range(2 if kind=='texture' else 1):
                nodes.append(dict(common,type='curve',points=[(x-scale,y+k*12),(x,y-scale),(x,y+scale),(x+scale,y+k*12)],width=max(2,scale*.07)))
        elif shape in ('rings','dots'):
            count=16 if shape=='dots' or kind=='texture' else 3
            for k in range(count):
                dx=(k%4-1.5)*scale*.35;dy=(k//4-1.5)*scale*.35
                r=scale*.035 if count==16 else scale*(.36+k*.24)
                nodes.append(dict(common,type='circle',x=x+dx if count==16 else x,y=y+dy if count==16 else y,r=r,
                    fill=shape=='dots',width=max(2,scale*.04)))
        elif shape=='diagonal_shapes':
            nodes.append(dict(common,type='polygon',points=[(x-scale,y+scale*.4),(x+scale*.2,y-scale*.5),(x+scale,y-scale*.3),(x-scale*.2,y+scale*.6)]))
        elif shape=='organic_blob':
            points=[]
            for k in range(65):
                a=2*math.pi*k/64;r=scale*(1+.16*math.sin(3*a)+.08*math.cos(5*a))
                points.append((x+r*math.cos(a),y+.7*r*math.sin(a)))
            nodes.append(dict(common,type='polygon',points=points))
        elif shape=='rays':
            for k in range(9):
                a=-math.pi*.9+k*math.pi*.12
                nodes.append(dict(common,type='line',points=[(x+.45*scale*math.cos(a),y+.45*scale*math.sin(a)),(x+scale*math.cos(a),y+scale*math.sin(a))],width=max(2,scale*.035)))
    return nodes


def background(artifact,W,H):
    import numpy as np
    config=artifact['background'];base=np.array(rgb(artifact['palette']['background']),dtype=np.float32)
    tint=np.array(rgb(artifact['palette'][config['tint']]),dtype=np.float32)
    end=base+(tint-base)*config['strength'];x=np.linspace(0,1,W)[None,:];y=np.linspace(0,1,H)[:,None]
    direction=config['direction'];mode=config['treatment']
    if mode=='solid':return Image.new('RGB',(W,H),rgb(artifact['palette']['background'])),f'<rect width="{W}" height="{H}" fill="{hexcolor(base)}"/>'
    if mode=='radial_glow':
        cx,cy=center(anchor_box(artifact['layout'],'title'));radius=max(W,H)*.85
        t=np.clip(1-np.sqrt(((x-cx)*W)**2+((y-cy)*H)**2)/radius,0,1)
        definition=f'<radialGradient id="gradiente_editorial" gradientUnits="userSpaceOnUse" cx="{cx*W}" cy="{cy*H}" r="{radius}"><stop stop-color="{hexcolor(end)}"/><stop offset="1" stop-color="{hexcolor(base)}"/></radialGradient>'
    else:
        t=np.broadcast_to(x,(H,W)) if direction=='horizontal' else np.broadcast_to(y,(H,W)) if direction=='vertical' else (x+y)/2
        x2,y2=(W,0) if direction=='horizontal' else (0,H) if direction=='vertical' else (W,H)
        # Igualar la proyeccion del gradiente SVG en una diagonal no cuadrada.
        if direction=='diagonal':t=(x*W*W+y*H*H)/(W*W+H*H)
        definition=f'<linearGradient id="gradiente_editorial" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{x2}" y2="{y2}"><stop stop-color="{hexcolor(base)}"/><stop offset="1" stop-color="{hexcolor(end)}"/></linearGradient>'
    pixels=np.clip(np.rint(base+(end-base)*t[:,:,None]),0,255).astype('uint8')
    return Image.fromarray(pixels),'<defs>'+definition+'</defs>'+f'<rect width="{W}" height="{H}" fill="url(#gradiente_editorial)"/>'


def draw_nodes(base,nodes,factor):
    image=base.convert('RGBA');svg=[]
    for node in nodes:
        color=rgb(node['color']);opacity=node['opacity']*factor
        layer=Image.new('RGBA',image.size);draw=ImageDraw.Draw(layer);fill=(*color,round(255*opacity));width=max(1,round(node.get('width',1)))
        attrs=f' data-function="{node["function"]}" data-anchor="{node["anchor"]}" opacity="{opacity}"'
        kind=node['type'];points=node.get('points',[])
        if kind=='circle':
            x,y,r=node['x'],node['y'],node['r'];box=(x-r,y-r,x+r,y+r)
            draw.ellipse(box,fill=fill if node['fill'] else None,outline=None if node['fill'] else fill,width=width)
            svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{node["color"] if node["fill"] else "none"}" stroke="{node["color"]}" stroke-width="{0 if node["fill"] else width}"{attrs}/>')
        elif kind=='polygon':
            draw.polygon(points,fill=fill);coords=' '.join(f'{a},{b}' for a,b in points)
            svg.append(f'<polygon points="{coords}" fill="{node["color"]}"{attrs}/>')
        elif kind=='curve':
            samples=[]
            for k in range(65):
                t=k/64;weights=((1-t)**3,3*(1-t)**2*t,3*(1-t)*t*t,t**3)
                samples.append(tuple(sum(p[i]*w for p,w in zip(points,weights)) for i in (0,1)))
            draw.line(samples,fill=fill,width=width,joint='curve')
            coords=' '.join(f'{a},{b}' for a,b in points[1:])
            svg.append(f'<path d="M {points[0][0]},{points[0][1]} C {coords}" fill="none" stroke="{node["color"]}" stroke-width="{width}"{attrs}/>')
        else:
            draw.line(points,fill=fill,width=width);coords=' '.join(f'{a},{b}' for a,b in points)
            svg.append(f'<polyline points="{coords}" fill="none" stroke="{node["color"]}" stroke-width="{width}"{attrs}/>')
        image=Image.alpha_composite(image,layer)
    return image.convert('RGB'),''.join(svg)


def render_layers(canvas,body_height,artifact):
    from componer import color_metrics,pixel_box
    validate_layers(artifact);W=canvas.width;H=body_height
    base,base_svg=background(artifact,W,H);nodes=primitives(artifact,W,H)
    visibility=[]
    if artifact.get('version')=='shared-design-v3':
        from visibilidad_adornos import resolve_visibility
        nodes,visibility=resolve_visibility(artifact,nodes,W,H,draw_nodes)
    layout=artifact['layout'];direct=set()
    for panel in layout['panels']:
        if panel.get('transparent'):direct.update(panel['fields'])
    for factor in (1.,.65,.35,0.):
        rendered,motifs_svg=draw_nodes(base,nodes,factor);contrasts=[]
        for key in direct:
            b=layout['blocks'][key];box=pixel_box(b,dict(x=0,y=0,width=W,height=H))
            contrasts.append(color_metrics(rendered,box,rgb(b['color']))['contrast_p10'])
        if not contrasts or min(contrasts)>=4.5:break
    else:raise ValueError('El fondo no permite leer los textos directos al contraste minimo.')
    canvas.paste(rendered,(0,0))
    svg=f'<defs><clipPath id="limite_fondo_compartido"><rect width="{W}" height="{H}"/></clipPath></defs><g id="fondo_compartido" data-plan-id="{artifact["plan_id"]}" clip-path="url(#limite_fondo_compartido)">'+base_svg+motifs_svg+'</g>'
    return svg,dict(plan_id=artifact['plan_id'],version='anchored-background-v2',resources=artifact['ornaments'],
        background=artifact['background'],resolved_layers=nodes,opacity_factor_for_readability=factor,
        ornament_visibility=visibility,
        direct_text_contrast_min=min(contrasts) if contrasts else None,whole_scene_protected=True,
        coordinates_source='semantic_anchors_from_measured_layout',random_placement=False,
        limitation='Escena completa sin segmentacion; las figuras se dibujan detras, no sustituyen su fondo interno.')
