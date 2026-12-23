"""Image-aware text columns and non-destructive logo compositing, isolated v3."""
import copy,hashlib,io,base64,json,html
from pathlib import Path
from PIL import Image,ImageOps,ImageDraw
import editorial_surfaces_v2 as v2
from institutional_policy import contrast,ink

FONT_RANGES=dict(v2.FONT_RANGES,descripcion=(26,30))
_CONTEXT={}

def recolor(job,data,image_path):
    result,d,evidence=v2.recolor(job,data,image_path)
    # Chromatic footer responds to the actual image; logo stays a supplied
    # monochrome mark, with background removed only by a rendering mask.
    fill=evidence['selected']['accent']
    result['footer_style']=dict(fill=fill,ink=ink(fill))
    result['identity_compositing']=dict(policy='monochrome-luminance-mask-v1',
        source_unchanged=True,official_master=False,pending_institutional_review=True)
    evidence.update(version='editorial-surfaces-v3',footer_fill=fill,
        logo_method='embedded original raster plus luminance mask; no generative redrawing',
        optional_text_surfaces='omit panel only when measured contrast_p10 >= 4.5')
    _CONTEXT.update(image_path=str(image_path),job=result,data=d)
    return result,d,evidence

def prepare_proposals(proposals,data):
    """Measure columns against this image; no rewrite of frozen public copy."""
    import sys
    sys.path.insert(0,'@@TEMPLATE@@/native_compositor')
    from componer import load_font,wrap_exact
    import numpy as np
    W=data['canvas']['width'];B=data['canvas']['body_height']
    image=Image.open(_CONTEXT['image_path']).convert('RGB').resize((W,B),Image.Resampling.LANCZOS)
    a=np.asarray(image,dtype=float)
    gray=a.mean(axis=2);edge=np.zeros((B,W));edge[:,1:]=np.abs(a[:,1:]-a[:,:-1]).max(axis=2)
    def h(text,size,width,bold=False):
        f=load_font(size,bold);lines=wrap_exact(text.strip(),f,width)
        if lines is None:raise ValueError('Una palabra no cabe en la columna propuesta.')
        up,down=f.getmetrics()
        return (len(lines)-1)*(up+down+max(2,round(size*.12)))+up+down+3,len(lines)
    desc=next(b for b in data['blocks'] if b['field']=='descripcion')
    sides=[]
    for side,x in (('left',40),('right',round(W*.39))):
        width=round(W*.57)
        sample=edge[240:660,x:x+width]
        sides.append(dict(side=side,x=x,density=float((sample>25).mean())))
    best=min(sides,key=lambda s:s['density'])
    decisions=[]
    for index,p in enumerate(proposals):
        width=round(W*(.57,.60,.54)[index%3]);x=40 if best['side']=='left' else W-width-40
        cursor=28
        for field in ('titulo','subtitulo','descripcion','informacion','cta'):
            block=next((b for b in data['blocks'] if b['field']==field),None)
            if not block:continue
            item=p[block['id']]
            if field=='titulo':
                # Full title bar: keep the existing title font, expand width.
                item.update(x=40,y=cursor,width=W-80,font=proposals[0][block['id']]['font'])
            elif field=='subtitulo':item.update(x=40,y=cursor,width=W-80,font=30)
            elif field=='descripcion':item.update(x=x,y=cursor,width=width,font=28)
            elif field=='informacion':item.update(x=x,y=cursor,width=width,font=27)
            else:item.update(x=x,y=cursor,width=width,font=28)
            height,lines=h(block['text'],item['font'],item['width'],field in ('titulo','subtitulo','cta'))
            decisions.append(dict(candidate=index+1,field=field,width=item['width'],font=item['font'],lines=lines,proposed_xy=[item['x'],item['y']]))
            cursor=item['y']+height+({'titulo':26,'subtitulo':64,'descripcion':64}.get(field,28))
    _CONTEXT.update(column_decisions=dict(side_candidates=sides,preferred_side=best['side'],measurements=decisions))
    return proposals

def composite_identity(canvas,svg,identity,report,footer_fill):
    """Remove flat source background with a display mask, retaining original bytes.

    This is an SVG/raster compositor operation, not a new logo asset. No stroke
    topology is generated. Protection space is outside the tight ink bounds.
    """
    source=Image.open(identity['path']).convert('RGB')
    if hashlib.sha256(Path(identity['path']).read_bytes()).hexdigest()!=identity['sha256']:
        raise ValueError('Ha cambiado el recurso de identidad original.')
    if identity.get('ink')!='negro':raise ValueError('La mascara de este prototipo exige el identificador negro sobre blanco.')
    gray=source.convert('L')
    mask=ImageOps.invert(gray)
    bbox=mask.point(lambda v:255 if v>32 else 0).getbbox()
    if not bbox:raise ValueError('Identificador sin tinta detectable.')
    x,y,w,h=report['box_px']
    sx=w/source.width;sy=h/source.height
    # Reframe original asset by viewBox/source bbox; never scale beyond the
    # original geometry or clip the protection area around it.
    cw,ch=bbox[2]-bbox[0],bbox[3]-bbox[1]
    width=round(cw*sx);height=round(ch*sy)
    mask=mask.crop(bbox).resize((width,height),Image.Resampling.LANCZOS)
    color=ink(footer_fill)
    stamp=Image.new('RGBA',(width,height),color);stamp.putalpha(mask)
    px=round(x+w-width);py=round(y+(h-height)/2)
    canvas.paste(stamp,(px,py),stamp)
    # Embed exact original source in SVG and apply luminance-to-alpha matrix.
    raw=Path(identity['path']).read_bytes();encoded=base64.b64encode(raw).decode()
    fg='1 1 1' if color=='#FFFFFF' else '0 0 0'
    rgb=' '.join([f'0 0 0 0 {v}' for v in fg.split()])
    matrix=rgb+' -0.2126 -0.7152 -0.0722 0 1'
    svg.append(f'<defs><filter id="identidad_tinta" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="{matrix}"/></filter></defs>')
    # Clip to ink bounds using nested viewport; original stored pixels remain intact.
    svg.append(f'<svg id="identificador_aportado" x="{px}" y="{py}" width="{width}" height="{height}" viewBox="{bbox[0]} {bbox[1]} {cw} {ch}" preserveAspectRatio="xMidYMid meet"><image width="{source.width}" height="{source.height}" filter="url(#identidad_tinta)" href="data:image/png;base64,{encoded}"/></svg>')
    return [px,py,width,height],dict(source_sha256=identity['sha256'],source_bbox=list(bbox),
        displayed_ink=color,source_file_changed=False,background_display_mask=True,
        crop_includes_entire_detected_ink=True,official_master=False)

def adapt_source(code):
    code=v2.adapt_source(code)
    start=code.index('        cx,cy,cw,ch=identity_report[\'clear_space_box_px\']\n        draw.rectangle')
    end=code.index('        cx,cy,cw,ch=identity_report[\'clear_space_box_px\']',start+20)
    # Replace the existing white reserve + raster paste + SVG image together.
    replacement='''        from editorial_surfaces_v3 import composite_identity
        logo_box,logo_compositing=composite_identity(canvas,svg,identity,identity_report,footer_fill)
        job['identity_compositing']=logo_compositing
'''
    code=code[:start]+replacement+code[end:]
    # Optional per-line alignment; drawing and SVG use exactly the same offset.
    needle="            for i,line in enumerate(fitted['lines']):\n                draw.text((rx,y+i*fitted['line_height'])"
    replacement="            for i,line in enumerate(fitted['lines']):\n                line_rx=rx+(column_width-fitted['font'].getlength(line))*(.5 if box.get('align')=='center' else 1 if box.get('align')=='right' else 0)\n                draw.text((line_rx,y+i*fitted['line_height'])"
    assert code.count(needle)==1;code=code.replace(needle,replacement,1)
    code=code.replace('<tspan x="{rx}" y="{y+fitted["ascent"]','<tspan x="{line_rx}" y="{y+fitted["ascent"]',1)
    return code

def install(namespace):
    import freedom_policy
    freedom_policy.FONT_RANGES=FONT_RANGES
    native=namespace['resolve'];native_metrics=namespace['metrics']
    def resolve(job,data,proposal,module):
        layout,repairs=native(job,data,proposal,module)
        W=data['canvas']['width'];B=data['canvas']['body_height']
        surface=Image.open(_CONTEXT['image_path']).convert('RGB').resize((W,B),Image.Resampling.LANCZOS)
        evidence=[]
        for key,box in layout['blocks'].items():
            field=box['field'];box['align']='left'
            x,y,w,h=module.pixel_box(box,dict(x=0,y=0,width=W,height=B))
            choices=['#000000','#FFFFFF']
            measures={c:module.color_metrics(surface,(x,y,w,h),tuple(int(c[i:i+2],16) for i in (1,3,5)))['contrast_p10'] for c in choices}
            color=max(choices,key=lambda c:measures[c]);plain=field!='titulo' and measures[color]>=4.5
            panel=next((p for p in layout.get('panels',[]) if key in p.get('fields',[])),None)
            if panel:
                panel['transparent']=plain
                panel['shape']='rectangle' if field=='titulo' else 'rounded'
            if plain:box['color']=color
            evidence.append(dict(block=key,field=field,transparent=plain,contrast_p10_on_image=measures[color],ink=box['color']))
        layout['text_surface_decisions']=evidence
        layout['column_decisions']=_CONTEXT['column_decisions']
        return layout,repairs
    def metrics(layout,data,repairs):
        result=native_metrics(layout,data,repairs)
        # Add text-on-image detail even when panels are transparent; avoid a
        # score that rewards covering protagonists simply by omitting a panel.
        grid=data['detail_map'];rows=len(grid);cols=len(grid[0]);covered=total=0.
        for iy,row in enumerate(grid):
            for ix,v in enumerate(row):
                total+=v;x=(ix+.5)/cols;y=(iy+.5)/rows
                if any(b['x']<=x<=b['x']+b['width'] and b['y']<=y<=b['y']+b['height'] for b in layout['blocks'].values()):covered+=v
        result['text_detail_coverage_proxy']=covered/(total or 1)
        result['score_lower_is_better']+=.2*result['text_detail_coverage_proxy']
        return result
    namespace.update(resolve=resolve,metrics=metrics)
