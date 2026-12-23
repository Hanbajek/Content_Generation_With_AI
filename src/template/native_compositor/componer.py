"""Componer una base visual completa con texto editable y validación técnica.

Las cajas se especifican sobre la imagen, en coordenadas normalizadas. La imagen
se contiene completa sobre el lienzo, dejando una banda separada para identidad.
No detecta semánticamente espacios. La validación institucional completa está pendiente.
"""
import argparse
import base64
import hashlib
import html
import io
import json
import math
import re
import shutil
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from identidad import identity_geometry

FIELDS=('titulo','subtitulo','descripcion','informacion','cta')
FONT_ROOT=Path('@@FONTS@@')
FONT_FAMILY='Ancizar Sans'

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def save_json(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

def rectangle(box):
    values=[float(box[k]) for k in ('x','y','width','height')]
    if not all(math.isfinite(v) for v in values): raise ValueError('Coordenadas no finitas.')
    x,y,w,h=values
    if min(x,y)<0 or min(w,h)<=0 or x+w>1+1e-9 or y+h>1+1e-9:
        raise ValueError(f'Caja fuera de la imagen: {values}')
    return x,y,w,h

def overlaps(a,b):
    ax,ay,aw,ah=rectangle(a); bx,by,bw,bh=rectangle(b)
    return ax<bx+bw-1e-9 and bx<ax+aw-1e-9 and ay<by+bh-1e-9 and by<ay+ah-1e-9

def validate_geometry(layout):
    if layout.get('coordinate_space')=='normalized_canvas_body':
        rectangle(layout['visual_area'])
        for box in list(layout['blocks'].values())+layout.get('panels',[]):
            if overlaps(box,layout['visual_area']):
                raise ValueError('Un bloque o panel invade el area visual separada.')
    if layout.get('coordinate_space')=='normalized_editorial_area':
        rectangle(layout['editorial_area']); rectangle(layout['visual_area'])
        if overlaps(layout['editorial_area'],layout['visual_area']):
            raise ValueError('El area editorial invade el area visual.')
    blocks=layout['blocks']; protected=layout.get('protected_regions',[])
    if not any(b.get('field', key)=='titulo' for key,b in blocks.items()) or any(b.get('field', key) not in FIELDS for key,b in blocks.items()):
        raise ValueError('Se requiere titulo y solo se admiten las funciones editoriales definidas.')
    for key,box in blocks.items():
        rectangle(box)
        for area in protected:
            if overlaps(box,area): raise ValueError(f'{key} invade una region protegida.')
    active=list(blocks)
    for i,key in enumerate(active):
        for other in active[i+1:]:
            if overlaps(blocks[key],blocks[other]): raise ValueError(f'Superposicion: {key} / {other}')
    if not 0.05<=float(layout.get('footer_fraction',.1))<=.25:
        raise ValueError('La banda de identidad operativa debe ocupar entre 5 y 25 % en este prototipo.')
    for panel in layout.get('panels',[]):
        px,py,pw,ph=rectangle(panel)
        if any(overlaps(panel,area) for area in protected):
            raise ValueError('Un panel de texto invade una region protegida.')
        fill=panel.get('fill','')
        if len(fill)!=7 or not fill.startswith('#') or any(c not in '0123456789abcdefABCDEF' for c in fill[1:]):
            raise ValueError('Color de panel invalido.')
        members=panel.get('fields',[])
        if not members or any(key not in blocks for key in members): raise ValueError('Panel sin campos validos.')
        for key in members:
            bx,by,bw,bh=rectangle(blocks[key])
            if bx<px or by<py or bx+bw>px+pw+1e-9 or by+bh>py+ph+1e-9:
                raise ValueError('El texto no esta contenido en su panel.')
        if any(overlaps(panel,b) for key,b in blocks.items() if key not in members):
            raise ValueError('El panel invade otro bloque de texto.')
    for i,panel in enumerate(layout.get('panels',[])):
        if any(overlaps(panel,other) for other in layout['panels'][i+1:]): raise ValueError('Paneles superpuestos.')

def font_path(bold=False):
    path=FONT_ROOT/'AncizarSans-Variable.ttf'
    if not path.exists(): raise FileNotFoundError(f'Falta Ancizar Sans; ejecutar consultar_identidad.ps1: {path}')
    return path


def load_font(size,bold=False):
    font=ImageFont.truetype(str(font_path(bold)),size)
    # La fuente variable descargada tiene Thin (100) como valor predeterminado.
    # Fijar el peso explícitamente para que PNG y SVG usen 400/700.
    font.set_variation_by_axes([700 if bold else 400])
    return font

def wrap_exact(text,font,width):
    lines=[]
    for paragraph in text.split('\n'):
        current=''
        if not paragraph.strip():
            lines.append(''); continue
        for word in paragraph.split():
            if font.getlength(word)>width:
                return None
            trial=(current+' '+word).strip()
            if current and font.getlength(trial)>width:
                lines.append(current); current=word
            else: current=trial
        lines.append(current)
    return lines

def fit_text(text,width,height,max_size,min_size,bold=False):
    if not text.strip(): raise ValueError('Texto vacio.')
    for size in range(int(max_size),int(min_size)-1,-1):
        font=load_font(size,bold)
        lines=wrap_exact(text,font,width)
        ascent,descent=font.getmetrics(); line_height=ascent+descent+max(2,round(size*.12))
        total_height=0 if lines is None else (len(lines)-1)*line_height+ascent+descent
        if lines is not None and total_height<=height:
            assert ' '.join(text.split())==' '.join(' '.join(lines).split())
            return dict(lines=lines,font=font,size=size,line_height=line_height,height=total_height,ascent=ascent)
    raise ValueError(f'El texto no cabe completo al tamano minimo {min_size}: {text[:60]}')

def luminance(color):
    values=[v/255 for v in color]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
    return sum(c*w for c,w in zip(linear,(.2126,.7152,.0722)))

def color_metrics(image,box,color):
    x,y,w,h=box
    sample=image.crop((x,y,x+w,y+h)).resize((24,24))
    pixels=list(sample.get_flattened_data() if hasattr(sample,'get_flattened_data') else sample.getdata())
    foreground=luminance(color)
    contrasts=sorted((max(foreground,luminance(p))+.05)/(min(foreground,luminance(p))+.05) for p in pixels)
    # Resumen de superficie, no una certificacion de accesibilidad o identidad.
    return dict(contrast_p10=round(contrasts[len(contrasts)//10],2),contrast_min=round(contrasts[0],2))

def pixel_box(box,transform):
    x,y,w,h=rectangle(box)
    return (round(transform['x']+x*transform['width']),round(transform['y']+y*transform['height']),
            round(w*transform['width']),round(h*transform['height']))

def confirmed_dependency(job):
    """El credito nace del campo de dependencia, nunca del CTA o los datos."""
    value=(job['texts'].get('dependencia') or '').strip()
    if 'datos_confirmados' in job:
        confirmed=str(job['datos_confirmados'].get('dependencia') or '').strip()
        if ' '.join(value.split()).casefold()!=' '.join(confirmed.split()).casefold():
            raise ValueError('El credito no coincide con el campo de dependencia confirmado.')
        value=confirmed
    if value and re.match(r'^(?:inscr[ií]b(?:ete|ase|ir|irse)\b|asist(?:e|ir)\b|participa(?:r)?\b|consulta(?:r)?\s+(?:el|la|los|las)\b|recuerda\b|ven\b|reg[ií]str(?:ate|arse)\b|fecha\s*:|hora\s*:|lugar\s*:|https?://)',value,re.I):
        raise ValueError('Una accion o un dato logistico no es una dependencia institucional.')
    return value

def footer_geometry(job,footer_fraction=.1):
    """Credito inferior derecho, separado de los datos, CTA y reserva del logo."""
    band,identity=identity_geometry(job,footer_fraction)
    text=confirmed_dependency(job)
    if not text:return band,identity,None
    W,H=job['canvas']['width'],job['canvas']['height'];ratio=min(W,H)/1080
    size=max(18,round(25*ratio));pad=max(8,round(12*ratio))
    fitted=fit_text(text,round(W*.40),H,size,size)
    height=fitted['height']+2*pad
    credit=dict(box_px=[round(W*.525),H-band-height-round(12*ratio),round(W*.44),height],
        text_box_px=[round(W*.545),H-band-height-round(12*ratio)+pad,round(W*.40),fitted['height']],fitted=fitted)
    return band+height+round(24*ratio),identity,credit

def validate_text_coverage(job,layout):
    """Cada carácter procede del texto confirmado, exactamente una vez."""
    expected={key for key in FIELDS if job['texts'].get(key)}
    spans={key:[] for key in expected}
    for block_id,box in layout['blocks'].items():
        field=box.get('field',block_id)
        if field not in spans:
            raise ValueError('Bloque con función vacía o desconocida.')
        start,end=box.get('start',0),box.get('end',len(job['texts'][field]))
        if type(start) is not int or type(end) is not int or not 0<=start<end<=len(job['texts'][field]):
            raise ValueError('Intervalo de texto inválido.')
        spans[field].append((start,end))
    for field,parts in spans.items():
        cursor=0
        for start,end in sorted(parts):
            if start!=cursor:
                raise ValueError('Contenido omitido o duplicado en '+field)
            cursor=end
        if cursor!=len(job['texts'][field]):
            raise ValueError('Contenido incompleto en '+field)


def compose(job,image_path,layout,out,logo_path=None):
    validate_geometry(layout)
    if job.get('shared_design',{}).get('version')=='shared-design-v3':
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'flujo_completo_v1'))
        from espacio_editorial import reading_order
        reading_order(job,layout)
    expected={key for key in FIELDS if job['texts'].get(key)}
    validate_text_coverage(job,layout)
    W,H=job['canvas']['width'],job['canvas']['height']
    if min(W,H)<256: raise ValueError('Lienzo demasiado pequeno.')
    source=ImageOps.exif_transpose(Image.open(image_path)).convert('RGB')
    band,identity_report,credit=footer_geometry(job,float(layout.get('footer_fraction',.1)))
    if identity_report and logo_path: raise ValueError('Solo se admite un identificador por pieza.')
    body_height=H-band
    visual_area=layout.get('visual_area',dict(x=0,y=0,width=1,height=1))
    vx,vy,vw,vh=pixel_box(visual_area,dict(x=0,y=0,width=W,height=body_height))
    contained=ImageOps.contain(source,(vw,vh),Image.Resampling.LANCZOS)
    transform=dict(x=vx+(vw-contained.width)//2,y=vy+(vh-contained.height)//2,width=contained.width,height=contained.height)
    text_transform=transform
    if layout.get('coordinate_space')=='normalized_canvas_body':
        text_transform=dict(x=0,y=0,width=W,height=body_height)
    if layout.get('coordinate_space')=='normalized_editorial_area':
        tx,ty,tw,th=pixel_box(layout['editorial_area'],dict(x=0,y=0,width=W,height=body_height))
        text_transform=dict(x=tx,y=ty,width=tw,height=th)
    canvas=Image.new('RGB',(W,H),'white');draw=ImageDraw.Draw(canvas);background_stops=[]
    if layout.get('background_mode')=='source_edge_gradient':
        from fondo_continuo import source_background,paint_background
        background_stops=source_background(source,transform,body_height)
        paint_background(draw,W,body_height,background_stops)
    elif layout.get('background_mode')=='editorial_paper_gradient':
        from fondo_continuo import paint_background
        background_stops=[dict(offset=0,color='#EEF5F9'),dict(offset=1,color='#FAF9F4')]
        paint_background(draw,W,body_height,background_stops)
    if job.get('shared_design'):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'flujo_completo_v1'))
        from diseno_compartido import render_background
        effects_svg,effects_report=render_background(canvas,body_height,job['shared_design'])
    else:
        from efectos_fondo import render_background_effects
        effects_svg,effects_report=render_background_effects(canvas,body_height,
            job.get('background_effects',{}).get('resources',[]),job.get('background_effects',{}).get('color','#172338'))
    canvas.paste(contained,(transform['x'],transform['y']))
    image_buffer=io.BytesIO(); source.save(image_buffer,format='PNG')
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         '<defs><style>@font-face{font-family:"Ancizar Sans";font-style:normal;font-weight:100 1000;src:url("data:font/ttf;base64,'+base64.b64encode(font_path().read_bytes()).decode()+'") format("truetype");}</style></defs>',
         '<rect width="100%" height="100%" fill="white"/>']
    if background_stops:
        from fondo_continuo import svg_background
        svg.append(svg_background(W,body_height,background_stops))
    svg.append(effects_svg)
    svg.append(f'<image id="base_visual_completa" x="{transform["x"]}" y="{transform["y"]}" width="{transform["width"]}" height="{transform["height"]}" preserveAspectRatio="xMidYMid meet" href="data:image/png;base64,{base64.b64encode(image_buffer.getvalue()).decode()}"/>')
    for i,panel in enumerate(layout.get('panels',[]),1):
        if panel.get('transparent'):continue
        x,y,w,h=pixel_box(panel,text_transform)
        draw.rectangle((x,y,x+w-1,y+h-1),fill=panel['fill'])
        role=html.escape(panel.get('role','texto'),quote=True)
        svg.append(f'<rect id="panel_texto_{i}" data-role="{role}" x="{x}" y="{y}" width="{w}" height="{h}" fill="{panel["fill"]}"/>')
    background=canvas.copy()
    report=[]; diagnostic=canvas.copy(); dd=ImageDraw.Draw(diagnostic)
    for area in layout.get('protected_regions',[]):
        x,y,w,h=pixel_box(area,transform); dd.rectangle((x,y,x+w,y+h),outline='#e24c30',width=3)
    for block_id,box in layout['blocks'].items():
        key=box.get('field',block_id)
        x,y,w,h=pixel_box(box,text_transform)
        source_text=job['texts'][key]
        text=source_text[box['start']:box['end']] if 'start' in box else source_text
        bold=box.get('bold',key in ('titulo','cta'))
        display_text=text.strip() if 'start' in box else text
        paragraphs=display_text.split('\n') if box.get('paragraph_columns') else [display_text]
        gap=16 if len(paragraphs)>1 else 0
        column_width=(w-gap*(len(paragraphs)-1))//len(paragraphs)
        runs=[]
        for column,paragraph in enumerate(paragraphs):
            fitted=fit_text(paragraph,column_width,h,box.get('max_font',40),box.get('min_font',20),bold)
            runs.append(dict(fitted=fitted,x=x+column*(column_width+gap)))
        rgb=tuple(int(box.get('color','#ffffff').lstrip('#')[i:i+2],16) for i in (0,2,4))
        metrics=color_metrics(background,(x,y,w,h),rgb)
        color=box.get('color','#ffffff')
        weight='bold' if bold else 'normal'
        original_attribute=html.escape(text,quote=True).replace('\n','&#10;')
        safe_id=html.escape(block_id,quote=True)
        svg.append(f'<g id="{safe_id}" data-field="{key}" data-original-text="{original_attribute}">')
        for run in runs:
            fitted=run['fitted']; rx=run['x']
            svg.append(f'<text font-family="{FONT_FAMILY}" font-size="{fitted["size"]}" font-weight="{weight}" fill="{color}" xml:space="preserve">')
            for i,line in enumerate(fitted['lines']):
                draw.text((rx,y+i*fitted['line_height']),line,font=fitted['font'],fill=rgb,anchor='lt')
                svg.append(f'<tspan x="{rx}" y="{y+fitted["ascent"]+i*fitted["line_height"]}">{html.escape(line)}</tspan>')
            svg.append('</text>')
        svg.append('</g>')
        dd.rectangle((x,y,x+w,y+h),outline='#00a88a',width=2)
        dd.text((x,y),key,font=load_font(18),fill='#00a88a')
        report.append(dict(field=key,block_id=block_id,source_span=[box.get('start',0),box.get('end',len(source_text))],text=text,lines=[line for run in runs for line in run['fitted']['lines']],font_sizes=[run['fitted']['size'] for run in runs],font_file=str(font_path(bold)),
                           box_px=[x,y,w,h],text_complete=True,**metrics))
    footer_y=body_height
    footer_text='Universidad Nacional de Colombia'
    dependency=confirmed_dependency(job)
    footer_items=[] if identity_report else [(footer_text,True)]
    base_band,_=identity_geometry(job,float(layout.get('footer_fraction',.1)))
    footer_cursor=H-base_band+18
    if credit:
        from paleta_editorial import panel_colors
        fill,color=panel_colors(job,'creditos');x,y,w,h=credit['box_px']
        draw.rectangle((x,y,x+w-1,y+h-1),fill=fill)
        svg.append(f'<rect id="panel_dependencia" data-role="creditos" x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')
        px,py,pw,ph=credit['text_box_px'];fitted=credit['fitted']
        dependency_attribute=html.escape(dependency,quote=True).replace('\n','&#10;')
        svg.append(f'<g id="dependencia" data-original-text="{dependency_attribute}"><text font-family="{FONT_FAMILY}" font-size="{fitted["size"]}" fill="{color}">')
        for i,line in enumerate(fitted['lines']):
            line_x=px+pw-fitted['font'].getlength(line)
            draw.text((line_x,py+i*fitted['line_height']),line,font=fitted['font'],fill=color,anchor='lt')
            svg.append(f'<tspan x="{line_x}" y="{py+fitted["ascent"]+i*fitted["line_height"]}">{html.escape(line)}</tspan>')
        svg.append('</text></g>')
        report.append(dict(field='dependencia',text=dependency,lines=fitted['lines'],font_sizes=[fitted['size']],
            text_complete=True,box_px=credit['text_box_px'],**color_metrics(Image.new('RGB',(w,h),fill),(0,0,w,h),tuple(int(color[i:i+2],16) for i in (1,3,5)))))
    for text,bold in footer_items:
        if not text: continue
        text_width=(identity_report['clear_space_box_px'][0]-W*.07) if identity_report else W*.68
        if identity_report and identity_report['position']=='central':
            # Creditos a la izquierda, completamente fuera de la reserva central.
            text_width=identity_report['clear_space_box_px'][0]-W*.07
        fitted=fit_text(text,text_width,H-footer_cursor-8,26 if bold else 23,18,bold)
        svg.append(f'<g id="{"institucion" if bold else "dependencia"}"><text font-family="{FONT_FAMILY}" font-size="{fitted["size"]}" font-weight="{"bold" if bold else "normal"}" fill="#172338">')
        for i,line in enumerate(fitted['lines']):
            draw.text((W*.05,footer_cursor+i*fitted['line_height']),line,font=fitted['font'],fill='#172338',anchor='lt')
            svg.append(f'<tspan x="{W*.05}" y="{footer_cursor+fitted["ascent"]+i*fitted["line_height"]}">{html.escape(line)}</tspan>')
        svg.append('</text></g>'); footer_cursor+=fitted['height']+8
    logo_box=None
    if identity_report:
        identity=job['identity_resource']; lx,ly,lw,lh=identity_report['box_px']
        original_logo=Image.open(identity['path']).convert('RGB')
        rendered=original_logo.resize((round(lw),round(lh)),Image.Resampling.LANCZOS)
        canvas.paste(rendered,(round(lx),round(ly)))
        # El SVG incorpora el PNG original completo, sin recomprimir ni deformar.
        data=Path(identity['path']).read_bytes()
        svg.append(f'<image id="identificador_aportado" x="{lx}" y="{ly}" width="{lw}" height="{lh}" preserveAspectRatio="xMidYMid meet" href="data:image/png;base64,{base64.b64encode(data).decode()}"/>')
        logo_box=identity_report['box_px']
        cx,cy,cw,ch=identity_report['clear_space_box_px']
        dd.rectangle((cx,cy,cx+cw,cy+ch),outline='#c05000',width=2)
    elif logo_path:
        with Image.open(logo_path) as im:
            logo=ImageOps.contain(im.convert('RGBA'),(round(W*.22),round(H*.07)),Image.Resampling.LANCZOS)
        lx=round(W*.73); ly=footer_y+(H-footer_y-logo.height)//2
        canvas.paste(logo,(lx,ly),logo)
        data=io.BytesIO(); logo.save(data,format='PNG')
        svg.append(f'<image id="identificador_aportado" x="{lx}" y="{ly}" width="{logo.width}" height="{logo.height}" href="data:image/png;base64,{base64.b64encode(data.getvalue()).decode()}"/>')
        logo_box=[lx,ly,logo.width,logo.height]
    svg.append('</svg>')
    out.mkdir(parents=True,exist_ok=True)
    canvas.save(out/'preview.png'); diagnostic.save(out/'diagnostico.png')
    (out/'composicion.svg').write_text(''.join(svg),encoding='utf-8')
    shutil.copy2(font_path(),out/'AncizarSans-Variable.ttf')
    shutil.copy2(FONT_ROOT/'OFL.txt',out/'OFL-Ancizar.txt')
    save_json(out/'layout.json',layout)
    warnings=[]
    if any(r['contrast_p10']<4.5 for r in report): warnings.append('Contraste de superficie bajo en alguna caja; revisar visualmente. Umbral operativo, no regla institucional.')
    warnings.extend(['Ancizar Sans integrada en el SVG; algunos editores requieren instalar la fuente adjunta para respetar su apariencia al editar.',
                     layout.get('method_warning','Regiones protegidas y zonas de texto elegidas manualmente para esta imagen; no hay deteccion semantica automatica.'),
                     'La banda inferior es una reserva operativa, no una especificacion oficial UNAL.'])
    if identity_report:
        warnings.append('Identificador recortado de JPG aportado: autenticidad del maestro, tamano fisico y aval institucional pendientes. Area conservadora basada en altura total, no medicion exacta del escudo.')
    validation=dict(geometry_pass=True,text_complete=True,full_image_preserved=True,image_transform=transform,
                    output_canvas=[W,H],source_size=list(source.size),footer_band=[0,footer_y,W,H-footer_y],
                    text_transform=text_transform,image_text_separated=layout.get('coordinate_space') in ('normalized_editorial_area','normalized_canvas_body'),
                    font_family=FONT_FAMILY,font_weights=[400,700],svg_font_embedded=True,font_sha256=hashlib.sha256(font_path().read_bytes()).hexdigest(),
                    editable_text_panels=sum(not p.get('transparent',False) for p in layout.get('panels',[]))+int(credit is not None),dependency_panel=credit['box_px'] if credit else None,
                    dependency_text=dependency,dependency_source='explicit_dependency_field' if dependency else None,
                    background_continuity=dict(mode=layout.get('background_mode','white'),stops=background_stops,method='Continuidad cromatica vectorial; no extension generativa de escena ni nuevos sujetos.'),
                    background_effects=effects_report,
                    blocks=report,warnings=warnings,institutional_status='pending',human_review='pending',logo_present=bool(logo_path or identity_report),identity_checks=identity_report)
    if job.get('shared_design',{}).get('version')=='shared-design-v3':
        from espacio_editorial import evaluate_space,diagnostic_svg
        validation['space_evaluation']=evaluate_space(job,layout)
        (out/'diagnostico_espacios.svg').write_text(diagnostic_svg(job,layout,validation['space_evaluation']),encoding='utf-8')
        save_json(out/'evaluacion_espacios.json',validation['space_evaluation'])
    save_json(out/'reporte_validacion.json',validation)
    package=dict(schema_version='full-composition-1',status='technical_draft',job=job,layout=layout,
                 base_image=str(Path(image_path).resolve()),base_sha256=hashlib.sha256(Path(image_path).read_bytes()).hexdigest(),
                 image_transform=transform,text_transform=text_transform,footer_logo_box=logo_box,identity_checks=identity_report,official_rules_validated=False,
                 exports=dict(preview='preview.png',editable_svg='composicion.svg',layout='layout.json',report='reporte_validacion.json'))
    save_json(out/'visual_package.json',package)
    return validation

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',type=Path,required=True); p.add_argument('--image',type=Path,required=True)
    p.add_argument('--layout',type=Path,required=True); p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--logo',type=Path)
    a=p.parse_args()
    if a.output_dir.exists() and any(a.output_dir.iterdir()): raise FileExistsError('Use una salida nueva para conservar las revisiones anteriores.')
    report=compose(read_json(a.job),a.image,read_json(a.layout),a.output_dir,a.logo)
    print(f'PASS: composicion completa y texto sin truncar. Borrador tecnico: {a.output_dir}',flush=True)
    print(json.dumps(dict(warnings=report['warnings'],institutional_status=report['institutional_status']),ensure_ascii=False),flush=True)

if __name__=='__main__': main()
