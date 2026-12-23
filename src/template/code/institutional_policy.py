"""Opt-in project preferences; no claim of official institutional validation."""
import copy
from PIL import Image, ImageOps

RULES = {
    'version': 'footer-left-image-palette-v1',
    'authority': 'user_project_preference_2026-11-08',
    'dependency': 'bottom_left_inside_horizontal_footer',
    'image': 'complete_image_contained_above_footer_no_crop_no_distortion',
    'footer': 'continuous_white_band_preserves_existing_identity_asset',
    'colors': 'sample_generated_image_choose_contrasting_ink',
    'official_regulation_changed': False,
}

def luminance(color):
    c=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    c=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in c]
    return sum(v*w for v,w in zip(c,(.2126,.7152,.0722)))

def contrast(a,b):
    lo,hi=sorted((luminance(a),luminance(b)))
    return (hi+.05)/(lo+.05)

def ink(fill):
    return max(('#000000','#FFFFFF'),key=lambda c:contrast(fill,c))

def recolor(job,data,image_path):
    """Keep text, typography and geometry; derive surfaces from actual image."""
    import colorsys
    im=ImageOps.exif_transpose(Image.open(image_path)).convert('RGB')
    im.thumbnail((160,160))
    quant=im.quantize(colors=12)
    palette=quant.getpalette()
    colors=[]
    for count,index in sorted(quant.getcolors(),reverse=True):
        rgb=palette[index*3:index*3+3]
        h,s,v=colorsys.rgb_to_hsv(*(c/255 for c in rgb))
        if s>.2 and .15<v<.99:
            colors.append((count,h,s,v,rgb))
    if not colors:
        colors=[(im.width*im.height,0.,0.,.35,[89,89,89])]
    primary=colors[0]
    accent=max(colors,key=lambda c:min(abs(c[1]-primary[1]),1-abs(c[1]-primary[1]))*c[2])
    def hx(h,s,v):
        return '#'+''.join(f'{round(c*255):02X}' for c in colorsys.hsv_to_rgb(h,s,v))
    dark=hx(primary[1],min(primary[2],.85),.30)
    light=hx(primary[1],min(primary[2]*.18,.15),.97)
    highlight=hx(accent[1],min(accent[2],.85),max(.50,min(accent[3],.85)))
    role_fill={'titulo':dark,'subtitulo':light,'descripcion':light,'informacion':light,'cta':highlight}
    result=copy.deepcopy(job);d=copy.deepcopy(data)
    for layout in (result['shared_design']['layout'],d['baseline_layout']):
        for key,box in layout['blocks'].items():
            field=box.get('field',key)
            box['color']=ink(role_fill.get(field,light))
        for panel in layout.get('panels',[]):
            members=panel.get('fields',[])
            field=next((layout['blocks'][k].get('field',k) for k in members if k in layout['blocks']),'descripcion')
            fill=role_fill.get(field,light)
            panel.update(fill=fill,transparent=False)
    result['footer_style']=dict(fill='#FFFFFF',ink=dark)
    evidence=dict(rules=RULES,source_colors=[dict(rgb=c[4],count=c[0]) for c in colors],
        selected=dict(primary=dark,secondary=light,accent=highlight),
        contrast_by_field={r:contrast(fill,ink(fill)) for r,fill in role_fill.items()},
        image_sample_method='12-color quantization; dominant chromatic hue and distinct accent',
        opaque_text_panels=True,public_text_unchanged=result['texts']==job['texts'])
    assert all(c>=4.5 for c in evidence['contrast_by_field'].values())
    return result,d,evidence

def adapt_source(code):
    """Adapt only a copied compositor, before existing isolated loaders execute."""
    start=code.index('def footer_geometry(')
    end=code.index('\ndef validate_text_coverage',start)
    code=code[:start]+'''def footer_geometry(job,footer_fraction=.1):
    band,identity=identity_geometry(job,footer_fraction)
    text=confirmed_dependency(job)
    if not text:return band,identity,None
    W,H=job['canvas']['width'],job['canvas']['height'];ratio=min(W,H)/1080
    size=max(18,round(25*ratio));pad=max(8,round(12*ratio))
    width=round(W*.40)
    if identity:width=min(width,round(identity['clear_space_box_px'][0]-W*.07))
    if width<80:raise ValueError('No cabe el credito izquierdo fuera de la reserva del identificador.')
    fitted=fit_text(text,width,H,size,size)
    height=fitted['height']+2*pad
    total=band+height+round(24*ratio)
    x=round(W*.045);y=H-total+(total-height)//2
    credit=dict(box_px=[x,y,width+2*pad,height],text_box_px=[x+pad,y+pad,width,fitted['height']],fitted=fitted)
    return total,identity,credit

''' +code[end:]
    code=code.replace("    footer_y=body_height",'''    footer_y=body_height
    footer_fill='#FFFFFF'
    draw.rectangle((0,footer_y,W-1,H-1),fill=footer_fill)
    svg.append(f'<rect id="franja_institucional" x="0" y="{footer_y}" width="{W}" height="{H-footer_y}" fill="{footer_fill}"/>')''',1)
    code=code.replace("fill,color=panel_colors(job,'creditos');x,y,w,h=credit['box_px']", "fill,color='#FFFFFF',job.get('footer_style',{}).get('ink','#172338');x,y,w,h=credit['box_px']",1)
    code=code.replace("line_x=px+pw-fitted['font'].getlength(line)","line_x=px",1)
    return code
