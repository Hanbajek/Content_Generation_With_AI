"""Typography choices inside model geometry; shared PNG/SVG measured renderer."""
import colorsys, copy, functools, html, json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONTS=Path('@@FONTS@@')
@functools.lru_cache(256)
def font(size,bold=False,italic=False):
    f=ImageFont.truetype(str(FONTS/('AncizarSans-Italic-Variable.ttf' if italic else 'AncizarSans-Variable.ttf')),int(size));f.set_variation_by_axes([700 if bold else 400]);return f
def e(value):return html.escape(str(value),quote=True)
def paint_panel(draw,x,y,w,h,panel,index):
    from typography_reference import paint_panel as old
    return old(draw,x,y,w,h,panel,index)
def apply_source(code):
    from typography_reference import apply_source as old
    code=old(code)
    return code.replace('from typography_reference import paint_panel','from automatic_typography import paint_panel').replace('from typography_reference import draw_block','from automatic_typography import draw_block')

def draw_block(canvas,svg,box,runs,x,y,w,h,color,weight,block_id,load_font):
    style=box.get('typographic_style',{});requested=list(style.get('features',[]));features=set(requested);reports=[]
    italic='italic' in features;bold=weight=='bold';align=box.get('align','left');surface=style.get('surface','full')
    if italic:
        import base64
        data=base64.b64encode((FONTS/'AncizarSans-Italic-Variable.ttf').read_bytes()).decode()
        svg.append('<defs><style>@font-face{font-family:"Ancizar Sans";font-style:italic;font-weight:100 1000;src:url("data:font/ttf;base64,'+data+'") format("truetype");}</style></defs>')
    for ri,run in enumerate(runs):
        lines=run['fitted']['lines'];rowheight=h/max(1,len(lines));maxsize=run['fitted']['size'];minimum=max(18,math.floor(maxsize*.85))
        for li,line in enumerate(lines):
            # Fit transformed glyph ink rather than only the nominal font.
            active=set(features);repairs=[]
            while True:
                success=False
                for size in range(maxsize,minimum-1,-1):
                    f=font(size,bold,italic);tracking=.8 if 'tracking' in active else 0
                    glyphs=[];word=0;advance=0
                    for j,ch in enumerate(line):
                        if j and line[j-1]==' ':word+=1
                        fs=round(size*.8) if 'scale' in active and word%2 else size;ff=font(fs,bold,italic)
                        gap=ff.getlength(line[:j+1])-ff.getlength(line[:j])+tracking
                        cy=5*math.sin(math.pi*j/max(1,len(line)-1)) if 'arc' in active else 0
                        glyphs.append((ch,advance,cy,ff,word,j));advance+=gap
                    # Compact rows need glyph padding, not an extra half-line.
                    # Four pixels contain the supported three-pixel outer stroke.
                    pad=4;inkheight=max(f.getbbox(line,anchor='ls')[3]-f.getbbox(line,anchor='ls')[1],size*.8)+2*pad+(5 if 'arc' in active else 0)
                    angle=0
                    if 'tilt' in active:
                        angle=-min(1.5,math.degrees(math.atan(max(0,rowheight-inkheight-6)/max(1,advance))))
                    rad=abs(math.radians(angle));rw=(advance+2*pad)*math.cos(rad)+inkheight*math.sin(rad);rh=(advance+2*pad)*math.sin(rad)+inkheight*math.cos(rad)
                    if rw<=w and rh<=rowheight:success=True;break
                if success:break
                optional=next((a for a in ('tilt','arc','tracking','stagger','outline','shadow') if a in active),None)
                if optional is None:
                    # The measured native box always remains available; this
                    # recoverable fallback removes styling, never public copy.
                    from typography_reference import draw_block as plain
                    safe=copy.deepcopy(box);safe['typographic_style']={}
                    records=plain(canvas,svg,safe,runs,x,y,w,h,color,weight,block_id,load_font)
                    return [dict(r,requested_features=requested,effective_features=[],repairs=['Treatment did not fit; preserved measured plain text']) for r in records]
                active.remove(optional);repairs.append('Removed '+optional+' to fit the measured box')
            tile=Image.new('RGBA',(math.ceil(advance)+2*pad,math.ceil(inkheight)));d=ImageDraw.Draw(tile)
            foreground=Image.new('L',tile.size);fd=ImageDraw.Draw(foreground)
            baseline=pad-f.getbbox(line,anchor='ls')[1];accent=style.get('accent',color)
            outline='#fffdf5' if color.lower() not in ('#ffffff','#fff') else '#16333e';sw=1 if active&{'outline','double'} else 0
            positions=[]
            for ch,gx,gy,ff,word,j in glyphs:
                ink=accent if ('word' in active and word%2) or ('glyph' in active and j%2) else color
                if 'shadow' in active:d.text((pad+gx+2,baseline+gy+2),ch,font=ff,fill=outline,anchor='ls')
                if 'double' in active:d.text((pad+gx,baseline+gy),ch,font=ff,fill=ink,anchor='ls',stroke_width=3,stroke_fill=accent)
                d.text((pad+gx,baseline+gy),ch,font=ff,fill=ink,anchor='ls',stroke_width=sw,stroke_fill=outline)
                fd.text((pad+gx,baseline+gy),ch,font=ff,fill=255,anchor='ls')
                positions.append((ch,pad+gx,baseline+gy,ff.size,ink))
            if 'gradient' in active:
                gradient=Image.new('RGBA',tile.size);gd=ImageDraw.Draw(gradient)
                a=tuple(int(color.lstrip('#')[i:i+2],16) for i in (0,2,4));z=tuple(int(accent.lstrip('#')[i:i+2],16) for i in (0,2,4))
                for yy in range(tile.height):
                    fraction=yy/max(1,tile.height-1);gd.line((0,yy,tile.width,yy),fill=tuple(round(v+(u-v)*fraction) for v,u in zip(a,z)))
                gradient.putalpha(foreground);tile.alpha_composite(gradient)
            underline_y=min(tile.height-2,round(baseline+4))
            if 'underline' in active:d.line((pad,underline_y,min(tile.width-pad,pad+advance*.45),underline_y),fill=accent,width=2)
            # Trimming is not used: clipping is checked on the actual alpha.
            bb=tile.getbbox()
            if bb and (bb[0]==0 or bb[2]>=tile.width or bb[3]>=tile.height):
                repairs.append('Ink touches tile edge; treatment requires visual inspection')
            if angle:tile=tile.rotate(-angle,Image.Resampling.BICUBIC,expand=True)
            if tile.width>w or tile.height>rowheight:raise ValueError('Measured transformed ink exceeds its reserve')
            factor=.5 if align=='center' else 1 if align=='right' else 0
            px=x+round((w-tile.width)*factor);py=y+round(li*rowheight+(rowheight-tile.height)/2)
            if 'stagger' in active and li%2:px=min(x+w-tile.width,px+min(20,w*.025))
            if surface=='lines':
                fill=style['panel_fill'];ImageDraw.Draw(canvas).rounded_rectangle((px,py,px+tile.width,py+tile.height),radius=4,fill=fill)
                svg.append(f'<rect x="{px}" y="{py}" width="{tile.width}" height="{tile.height}" rx="4" fill="{fill}"/>')
            canvas.paste(tile,(px,py),tile)
            rotation=f' transform="rotate({angle} {px+tile.width/2} {py+tile.height/2})"' if angle else ''
            svg.append(f'<g{rotation}>')
            gradient_id='gradient_'+block_id+'_'+str(ri)+'_'+str(li)
            if 'gradient' in active:svg.append(f'<defs><linearGradient id="{gradient_id}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{py}" y2="{py+tile.height}"><stop offset="0" stop-color="{color}"/><stop offset="1" stop-color="{accent}"/></linearGradient></defs>')
            for ch,gx,gy,fs,ink in positions:
                attrs=f'font-family="Ancizar Sans" font-size="{fs}" font-weight="{weight}" font-style="{"italic" if italic else "normal"}" xml:space="preserve"'
                if 'shadow' in active:svg.append(f'<text {attrs} x="{px+gx+2}" y="{py+gy+2}" fill="{outline}">{e(ch)}</text>')
                if 'double' in active:svg.append(f'<text {attrs} x="{px+gx}" y="{py+gy}" fill="{ink}" stroke="{accent}" stroke-width="6" paint-order="stroke fill">{e(ch)}</text>')
                if 'gradient' in active:ink='url(#'+gradient_id+')'
                svg.append(f'<text {attrs} x="{px+gx}" y="{py+gy}" fill="{ink}" stroke="{outline}" stroke-width="{sw}" paint-order="stroke fill">{e(ch)}</text>')
            if 'underline' in active:svg.append(f'<path d="M {px+pad} {py+underline_y} H {px+min(tile.width-pad,pad+advance*.45)}" stroke="{accent}" stroke-width="2"/>')
            svg.append('</g>')
            reports.append(dict(line=line,size=size,requested_features=requested,effective_features=sorted(active),surface=surface,ink_bbox=[px,py,tile.width,tile.height],angle=angle,repairs=repairs,inside_reserved_box=True))
    return reports

def install(namespace,plans_file):
    payload=json.loads(Path(plans_file).read_text('utf-8'));plans=payload['plans'];lookup={p['id']:p for p in plans};native=namespace['resolve'];per_block=payload.get('selection')=='model_per_block'
    def resolve(job,data,proposal,module):
        layout,repairs=native(job,data,proposal,module)
        if per_block:
            roles={entry['field']:copy.deepcopy(proposal[entry['id']]['typography']) for entry in data['blocks']}
            ident='qwen_por_bloque';plan=dict(id=ident,roles=roles)
        else:ident=proposal.get('_style_id','sobrio');plan=lookup[ident]
        W=data['canvas']['width'];B=data['canvas']['body_height']
        import editorial_surfaces_v3 as surfaces
        surface=Image.open(surfaces._CONTEXT['image_path']).convert('RGB').resize((W,B));decisions=[]
        quantized=surface.resize((64,64)).quantize(colors=10).convert('RGB').getcolors(4096)
        vivid=[]
        for count,rgb in quantized or []:
            hue,light,sat=colorsys.rgb_to_hls(*(v/255 for v in rgb))
            if .1<light<.88:vivid.append((count*(sat+.08),hue,sat))
        _,hue,sat=max(vivid) if vivid else (0,.53,.5)
        def tint(name):
            h=(hue+.48)%1 if name=='accent' else hue;l={'image':.31,'dark':.19,'light':.94,'accent':.3}[name];s=.22 if name=='light' else max(.42,min(.75,sat))
            return '#'+''.join(f'{round(v*255):02x}' for v in colorsys.hls_to_rgb(h,l,s))
        for key,box in layout['blocks'].items():
            field=box['field'];policy=plan['roles'].get(field,dict(surface='auto',shape='rounded',features=[]));policy=copy.deepcopy(policy)
            policy['features']=list(dict.fromkeys(policy['features']))
            if 'gradient' in policy['features']:policy['features']=[f for f in policy['features'] if f not in ('word','glyph')]
            elif 'word' in policy['features'] and 'glyph' in policy['features']:policy['features'].remove('glyph')
            x,y,w,h=module.pixel_box(box,dict(x=0,y=0,width=W,height=B))
            # Nearest-neighbour sampling retains dark/light patches. Averaging
            # a striped background to uniform grey falsely permits free text.
            sample=surface.crop((x,y,x+w,y+h)).resize((24,24),Image.Resampling.NEAREST)
            choices={ink:module.color_metrics(sample,(0,0,24,24),tuple(int(ink[i:i+2],16) for i in (1,3,5)))['contrast_p10'] for ink in ('#000000','#FFFFFF')}
            best=max(choices,key=choices.get);requested=policy['surface'];effective=requested
            if effective=='auto':effective='none' if choices[best]>=4.5 else 'full'
            if effective=='none' and choices[best]<4.5:effective='full';repairs.append(dict(block=key,reason='Panel restored because free text fails contrast threshold',contrast_p10=choices[best]))
            found=next((p for p in layout.get('panels',[]) if key in p.get('fields',[])),None)
            if found is None:
                found={k:box[k] for k in ('x','y','width','height')};found.update(fields=[key],fill=job.get('footer_style',{}).get('fill','#214b54'));layout.setdefault('panels',[]).append(found)
            from institutional_policy import ink
            fill=tint(policy.get('tint','image')) if per_block else found.get('fill','#214b54');found['fill']=fill;box['color']=best if effective=='none' else ink(fill)
            found.update(shape=policy['shape'],transparent=effective!='full')
            box['align']=proposal.get(key,{}).get('align',box.get('align','left'))
            # Accent stays inside the safe black/white family. This iteration
            # does not invent arbitrary low-contrast accent colors.
            accent='#f3d278' if box['color']=='#FFFFFF' else '#255469'
            accent_surface=sample if effective=='none' else Image.new('RGB',(24,24),fill)
            accent_contrast=module.color_metrics(accent_surface,(0,0,24,24),tuple(int(accent[i:i+2],16) for i in (1,3,5)))['contrast_p10']
            if accent_contrast<4.5:accent=box['color']
            box['typographic_style']=dict(features=policy['features'],surface=effective,panel_fill=fill,accent=accent)
            decisions.append(dict(block=key,field=field,requested_surface=requested,effective_surface=effective,features=policy['features'],shape=policy['shape'],contrast_p10=choices[best],ink=box['color'],accent=accent,accent_contrast_before_repair=accent_contrast))
        layout['automatic_typography']=dict(plan_id=ident,selected_by='Qwen per-block typography attributes' if per_block else 'Qwen proposal _style_id',plan=plan,decisions=decisions,contrast_repairs_allowed=True)
        return layout,repairs
    namespace['resolve']=resolve
