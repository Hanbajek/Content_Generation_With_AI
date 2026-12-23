"""Retain the complete generated background; move only vector ornaments and text panels."""
import copy,importlib.util,json,sys
from pathlib import Path
from continuous_composition import load_compositor,arrange,locate_illustrated_scene

def plan_content_budget(plan,brief):
    """Give the image generator a measured scene/text proportion before inference."""
    from continuous_composition import NATIVE
    sys.path[:0]=[str(NATIVE.parent),str(NATIVE.parent.parent/'flujo_completo_v1')]
    from componer import load_font,wrap_exact
    W=int(brief.get('canvas_width',1080));H=int(brief.get('canvas_height',1350))
    measurements=[]
    for field,size in (('titulo',64),('subtitulo',32),('descripcion',28),('informacion',26),('cta',29)):
        text=brief.get(field)
        if not isinstance(text,str) or not text.strip():continue
        font=load_font(size,field in ('titulo','subtitulo','cta'));lines=wrap_exact(text,font,W*.88)
        if lines is None:raise ValueError('Una palabra excede la zona editorial prevista: '+field)
        ascent,descent=font.getmetrics();height=(len(lines)-1)*(ascent+descent+max(2,round(size*.12)))+ascent+descent
        measurements.append(dict(field=field,characters=len(text),font_size=size,lines=len(lines),height_px=height))
    result=copy.deepcopy(plan)
    if not measurements:return result
    text_height=sum(m['height_px'] for m in measurements)+14*max(0,len(measurements)-1)+48
    footer=H*.12;available=H-footer-text_height-40
    share=max(.25,min(.70,available/H));upper=max(.12,min(.58,text_height/H))
    result['continuous_background_budget']=dict(text_measurements=measurements,text_height_px=text_height,canvas_width=W,canvas_height=H,estimated_scene_height_px=round(H*share),estimated_scene_share=share,quiet_upper_share=upper,composition='complete generated background plus separate editable ornaments and text panels',scene_cutout=False,ornaments_layer=True,prototype_thresholds_not_official_rules=True,if_too_dense='Replan text zones or request a shorter model draft; do not crop the protagonists.')
    if isinstance(result.get('prompt'),str):
        directive=f' Continuous full-frame environment. Complete main subjects in the lower {round(share*100)} percent of the canvas. Calm upper background about {round(upper*100)} percent. Natural integrated background.'
        first,comma,rest=result['prompt'].partition(',')
        result['prompt']=first+','+directive+(','+rest if comma else '')
    return result

def panel_layout(job,image,compositor):
    observation=locate_illustrated_scene(image)
    layout=arrange(job,observation['scene_bbox'],compositor,image)
    original=job['shared_design']['layout'];W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=compositor.footer_geometry(job,layout.get('footer_fraction',.1));B=H-band
    panels=[]
    for previous in original.get('panels',[]):
        members=[f for f in previous['fields'] if f in layout['blocks']]
        if not members:continue
        boxes=[layout['blocks'][f] for f in members]
        x=min(b['x'] for b in boxes)-6/W;y=min(b['y'] for b in boxes)-5/B
        right=max(b['x']+b['width'] for b in boxes)+6/W;bottom=max(b['y']+b['height'] for b in boxes)+5/B
        panel=copy.deepcopy(previous);panel.update(x=x,y=y,width=right-x,height=bottom-y,fields=members)
        panels.append(panel)
        # Preserve each panel's original foreground treatment as well as fill.
        for f in members:layout['blocks'][f]['color']=original['blocks'][f].get('color','#000000')
    layout['panels']=panels
    layout['scene_detail_box']=layout['protected_regions'][0]
    layout['method_warning']='Fondo y escena generados completos, sin recorte. Paneles adaptados al volumen textual; adornos vectoriales reubicados y recortados fuera de la banda de detalle. Localización por bordes limitada a ilustraciones de fondo simple.'
    compositor.validate_geometry(layout)
    chars=sum(len(job['texts'].get(b.get('field',k),'')[b.get('start',0):b.get('end',len(job['texts'].get(b.get('field',k),'')))]) for k,b in layout['blocks'].items())
    layout['content_budget']=dict(characters=chars,text_box_fraction=sum(b['width']*b['height'] for b in layout['blocks'].values()),scene_detail_height_fraction=observation['scene_bbox'][3]-observation['scene_bbox'][1],source_image_size=list(image.size),canvas_size=[W,H],strategy='measure all text at readable sizes, then pack styled panels around complete visible scene',new_generation=False,scene_resize_limitation='Existing generated scene scale is retained to avoid cropping. Its original dimensions constrain this recomposition; future image generation must use the planned scene/text budget.')
    return layout

def render_ornaments(canvas,B,job,layout):
    from PIL import Image,ImageDraw
    from fondos_editoriales import primitives,draw_nodes
    W=canvas.width;artifact=copy.deepcopy(job['shared_design']);artifact['layout']=layout
    nodes=primitives(artifact,W,B)
    scene=layout['scene_detail_box'];sy=scene['y']*B;ey=(scene['y']+scene['height'])*B
    groups={}
    for n in nodes:groups.setdefault(n['layer'],[]).append(n)
    relocated=[]
    for index,(layer,items) in enumerate(groups.items()):
        # Preserve motifs but put their centres on the background, at alternating
        # outer margins. Text panels may cover part of an ornament; figures may not.
        target_x=W*(.94 if index%2==0 else .08)
        target_y=(sy*.52) if index%2==0 else (ey+(B-ey)*.45)
        if index==2:target_y=sy*.85
        def center(n):
            if n['type']=='circle':return n['x'],n['y']
            ps=n['points'];return sum(p[0] for p in ps)/len(ps),sum(p[1] for p in ps)/len(ps)
        centers=[center(n) for n in items];cx=sum(p[0] for p in centers)/len(centers);cy=sum(p[1] for p in centers)/len(centers)
        dx,dy=target_x-cx,target_y-cy
        for n in items:
            if n['type']=='circle':n['x']+=dx;n['y']+=dy
            else:n['points']=[(x+dx,y+dy) for x,y in n['points']]
            n['placement']='background_margin_avoiding_main_scene';relocated.append(n)
    rendered,svg=draw_nodes(canvas,relocated,1.)
    mask=Image.new('L',canvas.size,0);draw=ImageDraw.Draw(mask);draw.rectangle((0,0,W-1,B-1),fill=255)
    draw.rectangle((0,max(0,round(sy)-8),W-1,min(B-1,round(ey)+8)),fill=0)
    canvas.paste(rendered,(0,0),mask)
    top=max(0,round(sy)-8);lower=min(B,round(ey)+8)
    clip=f'<defs><clipPath id="adornos_solo_fondo"><rect x="0" y="0" width="{W}" height="{top}"/><rect x="0" y="{lower}" width="{W}" height="{max(0,B-lower)}"/></clipPath></defs>'
    svg=clip+'<g id="adornos_reubicados" clip-path="url(#adornos_solo_fondo)">'+svg+'</g>'
    return svg,dict(original_motifs=job['shared_design']['ornaments'],resolved_nodes=relocated,scene_image_cropped=False,scene_image_alpha_mask=False,ornaments_vector_clipped=True,main_scene_protected=True)

def install(destination):
    module=load_compositor(destination)
    file=destination/'componer.py';code=file.read_text('utf-8')
    needle="    canvas.paste(contained,(transform['x'],transform['y']))"
    assert code.count(needle)==1
    code=code.replace(needle,needle+"\n    from ornaments_on_scene import render_ornaments\n    effects_svg,effects_report=render_ornaments(canvas,body_height,job,layout)",1)
    code=code.replace('    svg.append(effects_svg)\n','',1)
    lines=code.splitlines()
    i=next(i for i,line in enumerate(lines) if 'svg.append(f\'<image id="base_visual_completa"' in line)
    lines.insert(i+1,'    svg.append(effects_svg)');code='\n'.join(lines)+'\n'
    compile(code,str(file),'exec');file.write_text(code,encoding='utf-8')
    spec=importlib.util.spec_from_file_location('componer',file);module=importlib.util.module_from_spec(spec);sys.modules['componer']=module;spec.loader.exec_module(module)
    native=module.compose
    def compose(job,image_path,layout,out,logo_path=None):
        from PIL import Image
        image=Image.open(image_path).convert('RGB');W,H=job['canvas']['width'],job['canvas']['height']
        if abs(image.width/image.height-W/job.get("image_body_height",H))>.001:raise ValueError('Las proporciones requieren un nuevo plan; no se recortará la escena para encajarla.')
        revised=copy.deepcopy(job);revised['shared_design']['layout']=copy.deepcopy(layout)
        updated=panel_layout(revised,image,module);revised['shared_design']['layout']=updated
        report=native(revised,image_path,updated,out,logo_path)
        (Path(out)/'ornament_integration.json').write_text(json.dumps(dict(main_image_uncut=True,panels_retained=len(updated['panels']),content_budget=updated['content_budget'],background_effects=report['background_effects']),ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    module.compose=compose
    return module
