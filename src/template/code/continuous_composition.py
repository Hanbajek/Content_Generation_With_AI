"""Opt-in shared raster/SVG background and measured text packing around a visual scene."""
import copy,hashlib,importlib.util,json,math,sys
from pathlib import Path
PROJECT=Path('@@PROJECT_DATA@@')
NATIVE=Path('@@TEMPLATE@@/native_compositor/componer.py')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def locate_illustrated_scene(image):
    """Conservative edge-density band for flat-background illustrations, not semantic segmentation."""
    import numpy as np
    pixels=np.asarray(image.convert('RGB')).astype('float32');h,w=pixels.shape[:2]
    # Horizontal differences ignore flat horizontal background bands. Retain
    # every substantial detailed band, not only a preferred character.
    step=max(2,round(w/192));gradient=np.max(abs(pixels[:,step:]-pixels[:,:-step]),axis=2)
    density=(gradient>30).mean(axis=1);window=max(3,round(h/64))
    smooth=np.convolve(density,np.ones(window)/window,mode='same');flags=smooth>.035
    transitions=np.diff(np.r_[False,flags,False].astype(int))
    runs=[(int(a),int(b)) for a,b in zip(np.flatnonzero(transitions==1),np.flatnonzero(transitions==-1)) if b-a>=h*.035]
    if not runs:raise ValueError('No se pudo localizar una banda de escena con suficiente detalle; requiere otro método o revisión.')
    pad=max(12,round(h*.025));top=max(0,min(a for a,b in runs)-pad);bottom=min(h,max(b for a,b in runs)+pad)
    if bottom-top>h*.8:raise ValueError('El detalle ocupa casi toda la imagen; este localizador no encuentra reservas de texto seguras.')
    return dict(scene_bbox=[0.,top/h,1.,bottom/h],method='horizontal-edge-density bands with safety margin; illustration-only heuristic, not semantic segmentation',threshold=30,density_threshold=.035,vertical_margin_px=pad,detail_bands_px=runs,human_review_required=True)
def load_compositor(destination):
    destination.mkdir(parents=True,exist_ok=True)
    from editorial_surfaces_v3 import adapt_source
    code=adapt_source(NATIVE.read_text('utf-8'))
    needle="    visual_area=layout.get('visual_area',dict(x=0,y=0,width=1,height=1))"
    code=code.replace(needle,needle+"\n    integrated=layout.get('background_mode')=='generated_full_canvas'",1)
    needle="    text_transform=transform"
    replacement="""    if integrated:
        # Keep the complete image; do not stretch it or crop the characters.
        contained=ImageOps.contain(source,(W,body_height),Image.Resampling.LANCZOS)
        transform=dict(x=(W-contained.width)//2,y=(body_height-contained.height)//2,width=contained.width,height=contained.height)
    text_transform=transform
    if integrated:text_transform=dict(x=0,y=0,width=W,height=body_height)"""
    assert code.count(needle)==1;code=code.replace(needle,replacement,1)
    needle="    if job.get('shared_design'):\n"
    assert code.count(needle)==1
    code=code.replace(needle,"    if integrated:\n        effects_svg='';effects_report=dict(mode='generated_full_canvas',independent_background_disabled=True)\n    elif job.get('shared_design'):\n",1)
    needle="x,y,w,h=pixel_box(area,transform); dd.rectangle"
    assert code.count(needle)==1;code=code.replace(needle,"x,y,w,h=pixel_box(area,text_transform if integrated else transform); dd.rectangle",1)
    # The old occupancy metric counts visual_area as content; a full background
    # would spuriously score 100% coverage. Keep that metric out of this mode.
    needle="    if job.get('shared_design',{}).get('version')=='shared-design-v3':"
    head,sep,tail=code.rpartition(needle)
    assert sep;code=head+needle[:-1]+" and not integrated:"+tail
    compile(code,str(destination/'componer.py'),'exec')
    (destination/'componer.py').write_text(code,encoding='utf-8')
    sys.path[:0]=[str(NATIVE.parent),str(PROJECT/'modulo_visual_integrado/flujo_completo_v1')]
    spec=importlib.util.spec_from_file_location('componer',destination/'componer.py');module=importlib.util.module_from_spec(spec);sys.modules['componer']=module;spec.loader.exec_module(module)
    return module

def arrange(job,scene,compositor,image=None):
    original=job['shared_design']['layout'];layout=copy.deepcopy(original)
    W,H=job['canvas']['width'],job['canvas']['height'];band,_,_=compositor.footer_geometry(job,float(original.get('footer_fraction',.1)));B=H-band
    x0,y0,x1,y1=map(float,scene)
    if not (0<=x0<x1<=1 and 0<=y0<y1<=1):raise ValueError('Invalid protected scene bounding box')
    # Source occupies the full canvas in this experiment. A changed aspect ratio
    # needs explicit mapping instead of assuming the same source coordinates.
    top=max(0,int(y0*H)-24);bottom=min(B,int(y1*H)+24)
    zones=[(32,top-32),(bottom+12,B-bottom-36)]
    order=original.get('reading_order',list(original['blocks']))
    def measured(scale):
        result=[]
        for key in order:
            old=original['blocks'][key];field=old.get('field',key)
            text=job['texts'][field][old.get('start',0):old.get('end',len(job['texts'][field]))].strip()
            base={'titulo':64,'subtitulo':32,'descripcion':28,'informacion':26,'cta':29}[field]
            size=max({'titulo':36,'subtitulo':25,'descripcion':23,'informacion':23,'cta':25}[field],round(base*scale))
            font=compositor.load_font(size,field in ('titulo','subtitulo','cta'));lines=compositor.wrap_exact(text,font,W-100)
            if lines is None:return None
            a,d=font.getmetrics();height=(len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+3
            result.append((key,old,size,height))
        return result
    chosen=None
    for scale in (1.,.95,.9,.85,.8,.75):
        blocks=measured(scale)
        if blocks is None:continue
        for split in range(1,len(blocks)+1):
            groups=(blocks[:split],blocks[split:])
            if all(sum(r[3] for r in group)+14*max(0,len(group)-1)<=zone[1] for group,zone in zip(groups,zones)):
                chosen=(groups,scale);break
        if chosen:break
    if not chosen:raise ValueError('El texto no cabe en los espacios libres al tamaño mínimo sin tapar la escena. Debe replantearse el diseño.')
    layout.update(coordinate_space='normalized_shared_background',background_mode='generated_full_canvas',visual_area=dict(x=0,y=0,width=1,height=1),panels=[],blocks={},protected_regions=[dict(x=x0,y=y0*H/B,width=x1-x0,height=(y1-y0)*H/B)],reading_order=order,layout_family='scene_protected_continuous_background',method_warning='Banda de detalle localizada mediante densidad de bordes, para ilustraciones con fondo simple; revisar su caja protegida. No es segmentación semántica ni una validación institucional.')
    if layout['protected_regions'][0]['y']+layout['protected_regions'][0]['height']>1:raise ValueError('La escena invade la reserva institucional; no recortar automáticamente.')
    for group,zone in zip(chosen[0],zones):
        cursor=zone[0]
        for key,old,size,height in group:
            field=old.get('field',key);entry=copy.deepcopy(old)
            entry.update(x=50/W,y=cursor/B,width=(W-100)/W,height=height/B,min_font=size,max_font=size,bold=field in ('titulo','subtitulo','cta'),color='#003366' if cursor<top else '#FFFFFF')
            if image is not None:
                from PIL import ImageOps,Image
                surface=Image.new('RGB',(W,H),'white');fitted=ImageOps.contain(image,(W,H));surface.paste(fitted,((W-fitted.width)//2,(H-fitted.height)//2))
                candidates=['#003366','#FFFFFF','#000000']
                def contrast(color):return compositor.color_metrics(surface,(50,cursor,W-100,height),tuple(int(color[i:i+2],16) for i in (1,3,5)))['contrast_p10']
                entry['color']=max(candidates,key=contrast)
            layout['blocks'][key]=entry;cursor+=height+14
    compositor.validate_geometry(layout);compositor.validate_text_coverage(job,layout)
    return layout

def install(destination):
    """Opt-in only for copied illustration workflows; production modules untouched."""
    module=load_compositor(destination);native=module.compose
    def compose(job,image_path,layout,out,logo_path=None):
        from PIL import Image
        image=Image.open(image_path).convert('RGB')
        W,H=job['canvas']['width'],job['canvas']['height']
        if abs(image.width/image.height-W/H)>.001:raise ValueError('Composición continua: proporciones distintas; requiere un mapeo de escena verificado.')
        observation=locate_illustrated_scene(image)
        revised=copy.deepcopy(job);revised['shared_design']['layout']=copy.deepcopy(layout)
        updated=arrange(revised,observation['scene_bbox'],module,image)
        revised['shared_design']['layout']=updated
        report=native(revised,image_path,updated,out,logo_path)
        (Path(out)/'continuity_decision.json').write_text(json.dumps(dict(source_image_sha256=sha(image_path),scene=observation,texts_unchanged=job['texts']==revised['texts'],independent_background_disabled=True,public_copy_rewritten=False),ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    module.compose=compose
    return module
