"""Measured two-column editorial grouping for the isolated illustration proof."""
import copy

def arrange_groups(job,image,module,base_layout):
    layout=base_layout(job,image,module)
    old=copy.deepcopy(layout['blocks']);W,H=job['canvas']['width'],job['canvas']['height']
    band,_,_=module.footer_geometry(job,layout['footer_fraction']);B=H-band
    scene_top=layout['scene_detail_box']['y']*B
    def height(text,width,size,bold=False):
        font=module.load_font(size,bold);lines=module.wrap_exact(text.strip(),font,width)
        if lines is None:raise ValueError('Word exceeds available column width')
        a,d=font.getmetrics();return (len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+3
    # Search for readable column proportions, preserving a common baseline and
    # all original source spans. Do not silently drop text or cover the scene.
    selected=None
    for size in (23,22):
        for share in (.58,.55,.61):
            blocks={};icons=[];cursor=32
            def put(key,e,x,y,width,font,bold=False):
                field=e['field'];text=job['texts'][field][e.get('start',0):e.get('end',len(job['texts'][field]))]
                h=height(text,width,font,bold);b=copy.deepcopy(e)
                b.update(x=x/W,y=y/B,width=width/W,height=h/B,min_font=font,max_font=font,bold=bold)
                blocks[key]=b;return h
            for field,font,gap in [('titulo',56,14),('subtitulo',28,22)]:
                for key,e in old.items():
                    if e['field']==field:cursor+=put(key,e,50,cursor,W-100,font,True)+gap
            start=cursor;gap=40;usable=W-100;left=(usable-gap)*share;right_x=50+left+gap;right=W-50-right_x
            body_end=start
            for key,e in old.items():
                if e['field']=='descripcion':body_end+=put(key,e,50,body_end,left,size)+12
            info=[(k,e) for k,e in old.items() if e['field']=='informacion']
            if len(info)!=1:raise ValueError('Generic grouping required for fragmented logistics')
            key,e=info[0];text=job['texts']['informacion'];parts=text.splitlines(keepends=True)
            if len(parts)!=3 or not all(p.startswith(label) for p,label in zip(parts,('Fecha:','Hora:','Lugar:'))):
                raise ValueError('Unrecognized logistics; preserve original grouping')
            offset=0;info_end=start
            for i,part in enumerate(parts):
                entry=copy.deepcopy(e);entry.update(start=offset,end=offset+len(part));offset+=len(part)
                h=put(f'{key}_row_{i}',entry,right_x+42,info_end,right-42,size)
                icons.append(dict(kind=('calendar','clock','pin')[i],x=right_x,y=info_end+1,size=30))
                info_end+=h+12
            end=max(body_end,info_end)-12
            if end+12<=scene_top:
                selected=(blocks,icons,size,share,start,end);break
        if selected:break
    if selected is None:raise ValueError('Two columns do not fit at readable sizes; use another layout')
    blocks,icons,size,share,start,end=selected
    for key,e in old.items():
        if e['field']=='cta':
            scene_end=(layout['scene_detail_box']['y']+layout['scene_detail_box']['height'])*B
            text=job['texts']['cta'];font=28;h=height(text,W*.72,font,True)
            entry=copy.deepcopy(e);entry.update(x=50/W,y=(scene_end+30)/B,width=.72,height=h/B,min_font=font,max_font=font,bold=True)
            blocks[key]=entry
    panels=[]
    for panel in layout['panels']:
        members=[k for k in blocks if any(k==p or k.startswith(p+'_row_') for p in panel['fields'])]
        if not members:continue
        boxes=[blocks[k] for k in members];p=copy.deepcopy(panel)
        x=min(b['x'] for b in boxes)-8/W;y=min(b['y'] for b in boxes)-6/B
        r=max(b['x']+b['width'] for b in boxes)+8/W;bottom=max(b['y']+b['height'] for b in boxes)+6/B
        p.update(x=x,y=y,width=r-x,height=bottom-y,fields=members)
        # Retain panel semantics and editable geometry; white panels share paper.
        if p['fill'].lower()=='#ffffff':p['transparent']=True
        panels.append(p)
    layout.update(blocks=blocks,panels=panels,reading_order=list(blocks),logistics_icons=icons,layout_family='editorial_two_column_groups')
    layout['grouping_decision']=dict(method='measured search over column proportions at readable sizes',font_size=size,body_column_share=share,group_top_px=start,group_bottom_px=end,scene_top_px=scene_top,scene_unchanged=True,copy_unchanged=True,scope='isolated illustration prototype; not yet a general production planner')
    module.validate_geometry(layout);module.validate_text_coverage(job,layout)
    return layout
