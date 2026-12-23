"""Isolated layout policy: edge-to-edge image, quieter type, varied surfaces."""
import copy
from institutional_policy import adapt_source as original_source, recolor as original_recolor

FONT_RANGES={'titulo':(64,92),'subtitulo':(28,34),'descripcion':(24,28),'informacion':(24,28),'cta':(26,32)}

def recolor(job,data,image_path):
    result,d,evidence=original_recolor(job,data,image_path)
    result['footer_style']['fill']=evidence['selected']['secondary']
    # Geometry uses explicit useful height: no crop, distortion or side gutters.
    from PIL import Image
    with Image.open(image_path) as im:
        body=round(result['canvas']['width']*im.height/im.width)
    result['image_body_height']=body
    import sys
    sys.path.insert(0,'@@TEMPLATE@@/native_compositor')
    from identidad import identity_geometry
    for _ in range(20):
        base_band,_=identity_geometry(result)
        # Credit and identifier share a row, so reserve their maximum height
        # rather than stacking two independent bands as the older compositor did.
        target=body+max(base_band,110)
        if result['canvas']['height']==target:break
        result['canvas']['height']=target
    d['canvas'].update(body_height=body,full_height=result['canvas']['height'])
    for box in d['baseline_layout']['blocks'].values():
        field=box.get('field')
        if field in FONT_RANGES:
            lo,hi=FONT_RANGES[field];box.update(min_font=lo,max_font=hi)
    evidence.update(version='editorial-surfaces-v2',footer_fill=result['footer_style']['fill'],
        body_height=body,layout_shapes='title rectangle, rounded information panels, clipped-corner CTA',
        secondary_font_ranges=FONT_RANGES,title_size_preserved=True)
    return result,d,evidence

def prepare_proposals(proposals,data):
    """Three deterministic surface variants, no new LLM call or copy editing."""
    widths=({'subtitulo':.76,'descripcion':.64,'cta':.76},
            {'subtitulo':.65,'descripcion':.69,'cta':.66},
            {'subtitulo':.81,'descripcion':.60,'cta':.82})
    for index,p in enumerate(proposals):
        for b in data['blocks']:
            item=p[b['id']];field=b['field']
            if field=='titulo':continue
            item['font']={'subtitulo':30,'descripcion':26,'informacion':26,'cta':28}[field]
            item['width']=round(data['canvas']['width']*widths[index%3].get(field,.65))
            item['x']=round(data['canvas']['width']*(.05 if field=='subtitulo' else .30 if field=='descripcion' else .10))
            if item['x']+item['width']>data['canvas']['width']-32:item['x']=data['canvas']['width']-32-item['width']
            item['y']={'subtitulo':170,'descripcion':280,'informacion':650,'cta':760}[field]
    return proposals

def adapt_source(code):
    code=original_source(code)
    code=code.replace("    total=band+height+round(24*ratio)","    total=H-job['image_body_height'] if job.get('image_body_height') else band+height+round(24*ratio)")
    code=code.replace("    if not text:return band,identity,None","    if not text:return H-job['image_body_height'] if job.get('image_body_height') else band,identity,None")
    # H must be defined before the no-dependency branch as well.
    code=code.replace("    text=confirmed_dependency(job)\n    if not text:","    W,H=job['canvas']['width'],job['canvas']['height']\n    text=confirmed_dependency(job)\n    if not text:",1)
    code=code.replace("    footer_fill='#FFFFFF'","    footer_fill=job.get('footer_style',{}).get('fill','#FFFFFF')",1)
    code=code.replace("fill,color='#FFFFFF',job.get('footer_style',{}).get('ink','#172338')","fill,color=footer_fill,job.get('footer_style',{}).get('ink','#172338')",1)
    code=code.replace("        original_logo=Image.open(identity['path']).convert('RGB')",'''        cx,cy,cw,ch=identity_report['clear_space_box_px']
        draw.rectangle((round(cx),round(cy),round(cx+cw),round(cy+ch)),fill='white')
        svg.append(f'<rect id="reserva_identificador" x="{cx}" y="{cy}" width="{cw}" height="{ch}" fill="white"/>')
        original_logo=Image.open(identity['path']).convert('RGB')''',1)
    needle="        draw.rectangle((x,y,x+w-1,y+h-1),fill=panel['fill'])"
    assert code.count(needle)==1
    code=code.replace(needle,"        from editorial_surfaces_v2 import paint_panel\n        panel_svg=paint_panel(draw,x,y,w,h,panel,i)",1)
    needle='        svg.append(f\'<rect id="panel_texto_{i}" data-role="{role}" x="{x}" y="{y}" width="{w}" height="{h}" fill="{panel["fill"]}"/>\')'
    assert code.count(needle)==1
    code=code.replace(needle,'        svg.append(panel_svg)',1)
    return code

def paint_panel(draw,x,y,w,h,panel,index):
    import html
    fill=panel['fill'];role=panel.get('role','texto');kind=panel.get('shape','rounded')
    attr=f'id="panel_texto_{index}" data-role="{html.escape(role,quote=True)}" data-shape="{kind}" fill="{fill}"'
    if kind=='rectangle':
        draw.rectangle((x,y,x+w-1,y+h-1),fill=fill)
        return f'<rect {attr} x="{x}" y="{y}" width="{w}" height="{h}"/>'
    if kind=='clipped_corner':
        cut=8;points=[(x,y),(x+w-cut,y),(x+w,y+cut),(x+w,y+h),(x+cut,y+h),(x,y+h-cut)]
        draw.polygon(points,fill=fill)
        return f'<polygon {attr} points="'+ ' '.join(f'{px},{py}' for px,py in points)+'"/>'
    radius=12
    draw.rounded_rectangle((x,y,x+w-1,y+h-1),radius=radius,fill=fill)
    return f'<rect {attr} x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}"/>'

def install(namespace):
    import freedom_policy
    freedom_policy.FONT_RANGES=FONT_RANGES
    native=namespace['resolve']
    def resolve(job,data,proposal,module):
        layout,repairs=native(job,data,proposal,module)
        for p in layout.get('panels',[]):
            members=p.get('fields',[])
            field=next((layout['blocks'][k].get('field',k) for k in members if k in layout['blocks']),'descripcion')
            p['shape']='rectangle' if field=='titulo' else 'clipped_corner' if field=='cta' else 'rounded'
        layout['surface_policy']='editorial-surfaces-v2'
        return layout,repairs
    namespace['resolve']=resolve
