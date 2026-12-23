"""Active layout/icon helpers; historical filename retained for imports."""
import copy,datetime,html,json,os
from pathlib import Path
from PIL import Image,ImageDraw
import ornaments_on_scene as ornaments
from continuous_composition import NATIVE,sha

ROOT=Path(__file__).resolve().parents[1]
BASE_LAYOUT=ornaments.panel_layout
BASE_ORNAMENTS=ornaments.render_ornaments

def layout_reference(job,image,module):
    layout=BASE_LAYOUT(job,image,module)
    W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=module.footer_geometry(job,layout['footer_fraction']);B=H-band
    old=copy.deepcopy(layout['blocks']);blocks={};icons=[]
    margin=50;cursor=32
    def measured(text,size,width,bold):
        font=module.load_font(size,bold);lines=module.wrap_exact(text.strip(),font,width)
        if lines is None:raise ValueError('Text does not fit at the proposed width')
        a,d=font.getmetrics()
        return (len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+3
    def put(key,entry,x,y,width,size,bold=False):
        field=entry.get('field',key);text=job['texts'][field][entry.get('start',0):entry.get('end',len(job['texts'][field]))]
        height=measured(text,size,width,bold)
        block=copy.deepcopy(entry)
        block.update(x=x/W,y=y/B,width=width/W,height=height/B,min_font=size,max_font=size,bold=bold)
        blocks[key]=block
        return height
    # Larger title and a clear subtitle, while retaining their original panels.
    for field,size,bold,gap in [('titulo',56,True,14),('subtitulo',28,True,14),('descripcion',23,False,20)]:
        for key,entry in old.items():
            if entry['field']==field:cursor+=put(key,entry,margin,cursor,W-2*margin,size,bold)+gap
    info=[(key,value) for key,value in old.items() if value['field']=='informacion']
    if len(info)!=1:raise ValueError('This reference proof requires one complete logistics block')
    key,entry=info[0];text=job['texts']['informacion'];parts=text.splitlines(keepends=True)
    if len(parts)!=3 or not all(p.startswith(label) for p,label in zip(parts,('Fecha:','Hora:','Lugar:'))):
        raise ValueError('Unexpected logistics: use generic layout instead of guessing labels')
    offset=0;row_height=0
    for i,part in enumerate(parts):
        e=copy.deepcopy(entry);e.update(start=offset,end=offset+len(part));offset+=len(part)
        x=margin+48 if i!=1 else W*.57+48
        width=(W*.57-margin-64 if i==0 else W*.43-margin-48) if i<2 else W-2*margin-48
        h=put(f'{key}_row_{i}',e,x,cursor,width,23)
        icons.append(dict(kind=('calendar','clock','pin')[i],x=x-44,y=cursor+1,size=30))
        if i==0:row_height=h
        elif i==1:cursor+=max(row_height,h)+12
        else:cursor+=h
    scene_top=layout['scene_detail_box']['y']*B
    if cursor+12>scene_top:raise ValueError('Measured text crowds the scene; keep the previous composition')
    for key,entry in old.items():
        if entry['field']=='cta':
            y=max((layout['scene_detail_box']['y']+layout['scene_detail_box']['height'])*B+28,entry['y']*B)
            put(key,entry,margin,y,W-2*margin,28,True)
    layout['blocks']=blocks;layout['reading_order']=list(blocks);layout['logistics_icons']=icons
    panels=[]
    for panel in layout['panels']:
        members=[k for k in blocks if any(k==p or k.startswith(p+'_row_') for p in panel['fields'])]
        if not members:continue
        boxes=[blocks[k] for k in members]
        x=min(b['x'] for b in boxes)-6/W;y=min(b['y'] for b in boxes)-5/B
        r=max(b['x']+b['width'] for b in boxes)+6/W;bottom=max(b['y']+b['height'] for b in boxes)+5/B
        updated=copy.deepcopy(panel);updated.update(x=x,y=y,width=r-x,height=bottom-y,fields=members)
        # Keep logical editable panels, but let their white surfaces share the
        # actual generated paper background rather than painting visible tiles.
        if updated['fill'].lower()=='#ffffff':updated['transparent']=True
        panels.append(updated)
    layout['panels']=panels;layout['layout_family']='reference_inspired_continuous_editorial'
    layout['reference_constraints']=dict(main_scene_uncut=True,scene_scale_unchanged=True,white_panels_share_existing_background=True,logistics_icons_are_supporting_vectors=True,public_text_unchanged=True,reference_is_user_style_example_not_official_rule=True)
    module.validate_geometry(layout);module.validate_text_coverage(job,layout)
    return layout

def render_reference(canvas,B,job,layout):
    decorated=canvas.copy()
    svg,report=BASE_ORNAMENTS(decorated,B,job,layout)
    mask=Image.new('L',canvas.size,255);md=ImageDraw.Draw(mask);cutouts=[]
    W=canvas.width
    for block in layout['blocks'].values():
        x=round(block['x']*W)-8;y=round(block['y']*B)-6
        width=round(block['width']*W)+16;height=round(block['height']*B)+12
        md.rectangle((x,y,x+width,y+height),fill=0)
        cutouts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="black"/>')
    canvas.paste(decorated,(0,0),mask)
    svg='<defs><mask id="ornamentos_lectura"><rect width="100%" height="100%" fill="white"/>'+''.join(cutouts)+'</mask></defs><g mask="url(#ornamentos_lectura)">'+svg+'</g>'
    draw=ImageDraw.Draw(canvas);parts=[]
    for icon in layout.get('logistics_icons',[]):
        x,y,s=icon['x'],icon['y'],icon['size'];c='#0066cc';bg='#deedff'
        draw.rounded_rectangle((x-4,y-3,x+s+4,y+s+3),radius=7,fill=bg)
        parts.append(f'<g transform="translate({x},{y})" fill="none" stroke="{c}" stroke-width="2.5" stroke-linecap="round"><rect x="-4" y="-3" width="{s+8}" height="{s+6}" rx="7" fill="{bg}" stroke="none"/>')
        if icon['kind']=='calendar':
            draw.rounded_rectangle((x+3,y+5,x+s-3,y+s-3),radius=3,outline=c,width=2)
            draw.line((x+3,y+12,x+s-3,y+12),fill=c,width=2)
            parts.append('<rect x="3" y="5" width="24" height="22" rx="3"/><path d="M3 12H27 M9 2V8 M21 2V8"/>')
            for dx in (9,15,21):
                for dy in (17,22):draw.ellipse((x+dx-1,y+dy-1,x+dx+1,y+dy+1),fill=c);parts.append(f'<circle cx="{dx}" cy="{dy}" r="1"/>')
            for dx in (9,21):draw.line((x+dx,y+2,x+dx,y+8),fill=c,width=2)
        elif icon['kind']=='clock':
            draw.ellipse((x+2,y+2,x+s-2,y+s-2),outline=c,width=2);draw.line((x+15,y+7,x+15,y+16,x+22,y+20),fill=c,width=2)
            parts.append('<circle cx="15" cy="15" r="13"/><path d="M15 7V16L22 20"/>')
        else:
            draw.ellipse((x+6,y+2,x+24,y+20),outline=c,width=2);draw.line((x+7,y+16,x+15,y+28,x+23,y+16),fill=c,width=2);draw.ellipse((x+12,y+8,x+18,y+14),outline=c,width=2)
            parts.append('<path d="M7 16L15 28L23 16A9 9 0 1 0 7 16Z"/><circle cx="15" cy="11" r="3"/>')
        parts.append('</g>')
    report['reference_inspired_logistics_icons']=len(layout.get('logistics_icons',[]))
    return svg+''.join(parts),report




if __name__=='__main__':
    raise SystemExit('Composition helper; use tools/generate.py')
