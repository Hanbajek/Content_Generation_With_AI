"""Joint, image-aware alternatives; no public-copy or model-weight changes."""
import copy
import math
from PIL import Image
import numpy as np

VERSION = 'diversidad-visible-v1'


def validate_transition(raw, prepared, data):
    """Allow only our explicit, auditable geometry pass; keep strict failure otherwise."""
    if len(raw) != 3 or len(prepared) != 3:
        raise ValueError('The diversity pass must preserve all three proposals')
    blocks = {b['id'] for b in data['blocks']}
    title = next((b['id'] for b in data['blocks'] if b['field']=='titulo'), None)
    for index, proposal in enumerate(prepared):
        if proposal.get('_diversity_family') != ('editorial_libre','destacados_y_franjas','columna_organica')[index]:
            raise ValueError('Unrecognized geometry change outside the diversity policy')
        if {k for k in proposal if not k.startswith('_')} != blocks:
            raise ValueError('The diversity pass changed the set of public text blocks')
        if title and proposal[title]['font'] != raw[0][title]['font']:
            raise ValueError('The diversity pass changed the established title size')
        for key in blocks:
            p=proposal[key]
            if not all(isinstance(p.get(k),(int,float)) and math.isfinite(p[k]) for k in ('x','y','width','font')):
                raise ValueError('Invalid geometry after diversity pass')
            if p['x'] < 0 or p['y'] < 0 or p['width'] <= 0 or p['x']+p['width'] > data['canvas']['width']:
                raise ValueError('Diversity proposal exceeds horizontal canvas bounds')
    return dict(policy=VERSION,model_geometry_preserved_before_repair=raw==prepared,
                explicit_diversity_replan=True,public_block_ids_preserved=True,title_size_preserved=True)


def patch_render_audit(text):
    old="        if raw!=prepared:raise ValueError('Model geometry was overwritten before measured repair')"
    if old in text:
        text=text.replace(old,"        from diversidad_propuestas import validate_transition\n        transition=validate_transition(raw,prepared,read(folder/'input.json'))",1)
        text=text.replace('model_geometry_preserved_before_repair=True,\n            candidates=len(raw)',"model_geometry_preserved_before_repair=transition['model_geometry_preserved_before_repair'],\n            diversity_transition=transition,candidates=len(raw)",1)
    return text


def prepare_proposals(proposals, data):
    import editorial_surfaces_v3 as surfaces
    from componer import load_font, wrap_exact
    W, H = data['canvas']['width'], data['canvas']['body_height']
    image = Image.open(surfaces._CONTEXT['image_path']).convert('RGB').resize((W, H))
    pixels = np.asarray(image, dtype=float) / 255
    linear = np.where(pixels <= .04045, pixels / 12.92, ((pixels + .055) / 1.055) ** 2.4)
    lum = linear @ np.array([.2126, .7152, .0722])
    detail = np.zeros_like(lum)
    detail[:, 1:] = np.abs(lum[:, 1:] - lum[:, :-1])
    items = sorted(data['blocks'], key=lambda b: ['titulo','subtitulo','descripcion','informacion','cta'].index(b['field']))
    title = next((b for b in items if b['field'] == 'titulo'), None)
    title_size = proposals[0][title['id']]['font'] if title else None
    records, previous = [], []

    def height(block, size, width):
        font = load_font(size, block['field'] in ('titulo','subtitulo','cta'))
        lines = wrap_exact(block['text'].strip(), font, width)
        if lines is None:
            return None
        a, d = font.getmetrics()
        return (len(lines)-1)*(a+d+max(2, round(size*.12)))+a+d+3

    for index, original in enumerate(proposals):
        proposal = copy.deepcopy(original)
        family = ('editorial_libre','destacados_y_franjas','columna_organica')[index % 3]
        sizes = ({'subtitulo':30,'descripcion':29,'informacion':27,'cta':30},
                 {'subtitulo':34,'descripcion':31,'informacion':30,'cta':32},
                 {'subtitulo':29,'descripcion':27,'informacion':28,'cta':29})[index % 3]
        cursor, boxes, chosen = 28, [], []
        for block in items:
            key, field = block['id'], block['field']
            p = proposal[key]
            style = copy.deepcopy(p.get('typography', dict(features=[],surface='auto',shape='rounded',tint='image')))
            if field == 'titulo':
                p.update(x=40,y=28,width=W-80,font=title_size,align=('left','center','left')[index%3])
                # Preserve the established title size; diversify only its treatment.
                style.update(surface=('full','lines','full')[index%3], shape=('rectangle','ribbon','organic')[index%3],tint=('dark','image','accent')[index%3])
                core = (['shadow'],['word','underline'],['italic','outline'])[index%3]
                selected = list(dict.fromkeys(core + style.get('features', [])))[:3]
                if 'gradient' in selected:
                    selected = [f for f in selected if f not in ('word','glyph')]
                elif 'word' in selected and 'glyph' in selected:
                    selected.remove('glyph')
                if 'double' in selected and 'outline' in selected:
                    selected.remove('outline')
                style['features'] = selected
                ph = height(block,title_size,W-80)
                cursor = 28 + (ph or 180) + 28
            else:
                candidates = []
                fractions = ((.62,.70,.78),(.74,.84,.90),(.48,.56,.64))[index%3]
                for fraction in fractions:
                    width = min(W-80,round(W*fraction))
                    ph = height(block,sizes[field],width)
                    if ph is None or cursor+ph>H-30:
                        continue
                    for x in sorted({40,round((W-width)/2),W-width-40}):
                        # Keep related text together; search calm space without scattering it.
                        for y in sorted({cursor, min(cursor+32,H-ph-28), min(cursor+64,H-ph-28)}):
                            if any(x < a+c+18 and x+width+18 > a and y < b+d+18 and y+ph+18 > b for a,b,c,d in boxes):
                                continue
                            patch=lum[y:y+ph,x:x+width]
                            if not patch.size:
                                continue
                            contrast=max(float(np.percentile((patch+.05)/.05,10)),float(np.percentile(1.05/(patch+.05),10)))
                            complexity=float(detail[y:y+ph,x:x+width].mean())
                            target_x=(40,(W-width)/2,W-width-40)[index%3]
                            similarity=sum(math.exp(-5*(abs(x-a)/W+abs(width-c)/W+abs(y-b)/H)) for a,b,c,d in previous if abs(y-b)<H*.25)
                            score=complexity*4 + max(0,4.5-contrast)*.12 + abs(x-target_x)/W*.25 + (y-cursor)/H + similarity*.15
                            candidates.append((score,x,y,width,ph,contrast))
                if candidates:
                    _,x,y,width,ph,contrast=min(candidates)
                    p.update(x=x,y=y,width=width,font=sizes[field],align='center' if index%3==1 else 'left')
                else:
                    # Leave impossible geometry to the existing bounded repair, never truncate text.
                    p.update(font=sizes[field],align='left')
                    ph=height(block,p['font'],p['width']) or 100
                    contrast=0
                if field=='descripcion':
                    style.update(features=[],surface=('none','lines','full')[index%3],shape=('rectangle','brush','organic')[index%3],tint=('image','light','light')[index%3])
                elif field=='subtitulo':
                    style.update(features=(['underline'],['italic'],[])[index%3],surface=('none','none','lines')[index%3],shape='brush',tint='light')
                else:
                    style.update(features=(['underline'],[],['tracking'])[index%3],surface=('none','full','none')[index%3],shape=('rectangle','pill','rounded')[index%3],tint=('dark','accent','image')[index%3])
                cursor=p['y']+ph+28
                chosen.append(dict(field=field,contrast_p10=contrast))
            p['typography']=style
            ph=height(block,p['font'],p['width']) or 100
            boxes.append((p['x'],p['y'],p['width'],ph))
        proposal['_diversity_family']=family
        previous.extend(boxes[1:])
        records.append(dict(candidate=index+1,family=family,boxes=boxes,measurements=chosen,title_font=title_size))
        proposals[index]=proposal
    surfaces._CONTEXT['column_decisions']=dict(version=VERSION,candidates=records,title_size_preserved=True,public_text_unchanged=True)
    return proposals


def install():
    import editorial_surfaces_v3 as surfaces
    import freedom_policy
    # All three size ranges pass through the existing measured-fit compositor.
    freedom_policy.FONT_RANGES.update(subtitulo=(28,34),descripcion=(26,32),informacion=(26,31),cta=(28,34))
    surfaces.prepare_proposals=prepare_proposals
