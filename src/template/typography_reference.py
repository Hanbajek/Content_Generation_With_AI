"""Reference-derived typographic treatments for editable SVG and matching PNG.

The existing font is retained. References motivate treatments, not new facts or
copy. Shapes/effects are approximations, not cloned institutional templates.
"""
import copy
import html
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw


def paint_panel(draw,x,y,w,h,panel,index):
    from editorial_surfaces_v2 import paint_panel as plain
    shape=panel.get('shape','rectangle')
    if shape not in ('organic','ribbon','torn','brush','pill'):
        return plain(draw,x,y,w,h,panel,index)
    attrs=f'id="panel_texto_{index}" data-shape="{shape}" fill="{panel["fill"]}"'
    if shape=='pill':
        radius=min(h/2,36)
        draw.rounded_rectangle((x,y,x+w-1,y+h-1),radius=radius,fill=panel['fill'])
        return f'<rect {attrs} x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}"/>'
    if shape=='ribbon':
        c=min(12,w*.025,h*.18)
        points=[(x+c,y),(x+w,y),(x+w-c,y+h/2),(x+w,y+h),(x,y+h),(x+c,y+h/2)]
    elif shape in ('torn','brush'):
        n=34;amplitude=3 if shape=='torn' else 5
        points=[(x+w*i/n,y+amplitude*(1+math.sin(i*2.7))/2) for i in range(n+1)]
        points += [(x+w*i/n,y+h-amplitude*(1+math.sin(i*2.1))/2) for i in reversed(range(n+1))]
    else:
        # Gently asymmetric organic silhouette, kept inside the reserved box.
        n=48
        points=[(x+w*i/n,y+4+4*math.sin(i/n*math.pi*2)) for i in range(n+1)]
        points += [(x+w*i/n,y+h-4-4*math.sin(i/n*math.pi*2+1)) for i in reversed(range(n+1))]
    draw.polygon(points,fill=panel['fill'])
    return f'<polygon {attrs} points="'+ ' '.join(f'{a:.2f},{b:.2f}' for a,b in points)+'"/>'


def draw_block(canvas,svg,box,runs,x,y,w,h,color,weight,block_id,load_font):
    """Apply effects inside the measured text box. Never alter characters.

    PNG uses glyph rasterization; SVG retains editable text and paths. The arc
    renderer is available but only selected when a reference/user permits it.
    """
    style=box.get('typographic_style',{})
    mode=style.get('path','straight')
    effect=style.get('effect','none')
    decoration=style.get('decoration','none')
    outline=('#FFFFFF' if color.upper() not in ('#FFFFFF','#FFF') else '#183744')
    stroke=1 if effect=='outline' else 0
    records=[]
    for run_index,run in enumerate(runs):
        fitted=run['fitted'];lines=fitted['lines'];rx=run['x']
        line_height=h/max(1,len(lines))
        for i,line in enumerate(lines):
            size=fitted['size'];angle=-3 if mode=='tilt' else 0
            requested_angle=angle
            # A long call to action cannot accept the same tilt as a short
            # sticker. Bound the angle by the real available line height.
            if angle:
                initial=load_font(size,weight=='bold')
                bb=initial.getbbox(line,anchor='lt')
                room=max(0,line_height-(bb[3]-bb[1]+12))
                angle=-min(3,math.degrees(math.atan(room/max(1,initial.getlength(line)+10))))
            # Fit the actual rotated ink including its stroke and shadow.
            minimum=max(20,round(size*.78))
            while size>=minimum:
                font=load_font(size,weight=='bold')
                bbox=font.getbbox(line,anchor='lt')
                ink_w=math.ceil(font.getlength(line))+10
                ink_h=max(1,bbox[3]-bbox[1])+10
                rad=abs(math.radians(angle))
                rw=ink_w*math.cos(rad)+ink_h*math.sin(rad)
                rh=ink_h*math.cos(rad)+ink_w*math.sin(rad)
                if rw<=w and rh+(12 if mode=='arc' else 0)<=line_height:break
                size-=1
            if size<minimum:raise ValueError('El tratamiento no cabe sin comprometer la lectura.')
            length=font.getlength(line)
            offset=(min(26,w*.03) if mode=='staggered_lines' and i%2 else 0)
            align=box.get('align','left')
            left=x+(w-length)*(0.5 if align=='center' else 1 if align=='right' else 0)
            left=max(x+5,min(left+offset,x+w-length-5))
            top=y+i*line_height+max(0,(line_height-rh)/2)
            attrs=f'font-family="Ancizar Sans" font-size="{size}" font-weight="{weight}" fill="{color}"'
            attrs+=f' stroke="{outline}" stroke-width="{stroke}" stroke-linejoin="round" paint-order="stroke fill"'
            if decoration=='underline' and box.get('field') in ('titulo','cta'):
                yy=min(y+h-2,top+ink_h+1)
                ImageDraw.Draw(canvas).line((left,yy,left+length*.32,yy),fill=color,width=2)
                svg.append(f'<path d="M {left} {yy} H {left+length*.32}" stroke="{color}" stroke-width="2"/>')
            if mode=='arc' and len(line)<64:
                # Quadratic path, mild 8 px sag. Each raster glyph is positioned
                # and rotated on the same curve; SVG text stays editable.
                amplitude=8.;baseline=top+font.getmetrics()[0]
                path_id='path_'+block_id+'_'+str(run_index)+'_'+str(i)
                svg.append(f'<defs><path id="{path_id}" d="M {left} {baseline} Q {left+length/2} {baseline+2*amplitude} {left+length} {baseline}"/></defs>')
                svg.append(f'<text {attrs}><textPath href="#{path_id}">{html.escape(line)}</textPath></text>')
                for k,char in enumerate(line):
                    advance=font.getlength(line[:k]);cw=font.getlength(line[:k+1])-advance
                    t=(advance+cw/2)/max(1,length);cy=baseline+4*amplitude*t*(1-t)
                    degrees=math.degrees(math.atan(4*amplitude*(1-2*t)/max(1,length)))
                    tile=Image.new('RGBA',(math.ceil(cw)+size*2,size*3),(0,0,0,0));dd=ImageDraw.Draw(tile)
                    dd.text((tile.width/2,size*1.5),char,font=font,fill=color,anchor='ms',stroke_width=stroke,stroke_fill=outline)
                    tile=tile.rotate(-degrees,resample=Image.Resampling.BICUBIC,expand=False)
                    canvas.paste(tile,(round(left+advance+cw/2-tile.width/2),round(cy-size*1.5)),tile)
            else:
                tile=Image.new('RGBA',(ink_w,ink_h),(0,0,0,0));dd=ImageDraw.Draw(tile)
                if effect=='shadow':dd.text((7,7),line,font=font,fill=outline,anchor='lt')
                dd.text((5,5),line,font=font,fill=color,anchor='lt',stroke_width=stroke,stroke_fill=outline)
                tile=tile.rotate(-angle,resample=Image.Resampling.BICUBIC,expand=True)
                if tile.width>w or tile.height>line_height:
                    raise ValueError('La caja de tinta transformada excede la reserva medida.')
                px=round(max(x,min(left-5,x+w-tile.width)));py=round(top)
                canvas.paste(tile,(px,py),tile)
                # SVG baseline derived from the same top anchor and ink bbox.
                baseline=top+5-font.getbbox(line,anchor='ls')[1]
                cx=left;cy=top+5
                transform=f' transform="rotate({angle} {cx} {cy})"' if angle else ''
                if effect=='shadow':svg.append(f'<text {attrs.replace(chr(34)+color+chr(34),chr(34)+outline+chr(34),1)} x="{left+2}" y="{baseline+2}"{transform}>{html.escape(line)}</text>')
                svg.append(f'<text {attrs} x="{left}" y="{baseline}"{transform}>{html.escape(line)}</text>')
            records.append(dict(line=line,size=size,path=mode,effect=effect,requested_angle=requested_angle,angle=angle,ink_bbox=[left,top,rw,rh],inside_reserved_box=True))
    return records


def apply_source(code):
    needle='from editorial_surfaces_v2 import paint_panel'
    assert needle in code
    code=code.replace(needle,'from typography_reference import paint_panel',1)
    start=code.index('        for run in runs:\n            fitted=run[\'fitted\']; rx=run[\'x\']')
    end=code.index("        svg.append('</g>')",start)
    code=code[:start]+'''        from typography_reference import draw_block
        typography_report=draw_block(canvas,svg,box,runs,x,y,w,h,color,weight,block_id,load_font)
'''+code[end:]
    needle='box_px=[x,y,w,h],text_complete=True,**metrics)'
    assert needle in code
    code=code.replace(needle,'box_px=[x,y,w,h],text_complete=True,typography_report=typography_report,**metrics)',1)
    return code


def install(namespace,retrieval_file):
    """Decorate final measured boxes; preserve public spans and geometry."""
    references=json.loads(Path(retrieval_file).read_text('utf-8'))['selected']
    native=namespace['resolve']
    def resolve(job,data,proposal,module):
        layout,repairs=native(job,data,proposal,module)
        index=data.get('_proposal_index',0)%len(references)
        ref=references[index];recipe=ref['recipe']
        for key,box in layout['blocks'].items():
            field=box['field']
            box['typographic_style']=dict(path=recipe['title_path'] if field=='titulo' else recipe.get('label_path','straight') if field=='cta' else 'straight',effect=recipe['effect'] if field=='titulo' else 'none',decoration=recipe.get('decoration','none') if field in ('titulo','cta') else 'none')
            if field=='titulo' or field=='cta':
                panel=next((p for p in layout.get('panels',[]) if key in p.get('fields',[])),None)
                if panel:
                    panel.update(shape=recipe['panel'],transparent=False)
                    from institutional_policy import ink
                    box['color']=ink(panel['fill'])
        layout['typographic_reference']=dict(id=ref['id'],recipe=recipe,source_image_sha256=ref['image_sha256'],reference_observed=True,exact_template_copy=False)
        return layout,repairs
    namespace['resolve']=resolve
