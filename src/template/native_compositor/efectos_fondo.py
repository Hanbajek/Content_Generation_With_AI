"""Efectos vectoriales bajo la foto completa: no alteran sus sujetos."""
import re
import numpy as np
from PIL import Image

def render_background_effects(canvas,body_height,resources,color):
    if not resources:return '',dict(enabled=False,rendered=[])
    if not isinstance(resources,list) or any(not isinstance(s,str) for s in resources):raise ValueError('Recursos de fondo inválidos.')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}',color):raise ValueError('Color de efecto inválido.')
    kinds=[]
    for value in resources:
        if re.fullmatch(r'fade|gradient|gradient or fade|degradado',value.strip(),re.I):kind='fade'
        elif re.fullmatch(r'light|soft light|soft lighting|luz',value.strip(),re.I):kind='light'
        else:raise ValueError('Recurso gráfico todavía no implementado: '+value)
        if kind not in kinds:kinds.append(kind)
    width=canvas.width;height=int(body_height)
    if not 0<height<=canvas.height:raise ValueError('Área de fondo inválida.')
    surface=np.asarray(canvas.crop((0,0,width,height)),dtype=np.float32).copy()
    y,x=np.mgrid[0:height,0:width].astype(np.float32)
    definitions=[];shapes=[]
    if 'fade' in kinds:
        alpha=(.22*(1-y/max(1,height-1)))[...,None]
        tint=np.array([int(color[i:i+2],16) for i in (1,3,5)],dtype=np.float32)
        surface=surface*(1-alpha)+tint*alpha
        definitions.append(f'<linearGradient id="efecto_degradado" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity="0.22"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient>')
        shapes.append(f'<rect id="degradado_editable" width="{width}" height="{height}" fill="url(#efecto_degradado)"/>')
    if 'light' in kinds:
        distance=np.sqrt(((x/width-.15)/.8)**2+((y/height-.12)/.8)**2)
        alpha=(.18*np.maximum(0,1-distance))[...,None]
        surface=surface*(1-alpha)+255*alpha
        definitions.append('<radialGradient id="efecto_luz" cx="0.15" cy="0.12" r="0.8"><stop offset="0" stop-color="white" stop-opacity="0.18"/><stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>')
        shapes.append(f'<rect id="luz_editable" width="{width}" height="{height}" fill="url(#efecto_luz)"/>')
    canvas.paste(Image.fromarray(np.clip(np.rint(surface),0,255).astype(np.uint8)),(0,0))
    svg='<g id="efectos_fondo_editables"><defs>'+''.join(definitions)+'</defs>'+''.join(shapes)+'</g>'
    return svg,dict(enabled=True,requested=resources,rendered=kinds,color=color,
        position='below_complete_photograph_and_text',subject_protection='Entire opaque photograph is drawn above effects; text layout must remain disjoint.',
        color_policy='Prototype palette, not an official institutional color specification.')
