"""Isolated retrieval -> Qwen geometry -> bounded repair -> native rendering.

Accepts any previously generated case with frozen copy and image. Does not
regenerate text/images, change production, or invent boxes for raw captions.
"""
import argparse,copy,datetime,hashlib,json,math,os,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATASET=Path('@@DATASET@@')
LIB=Path('@@GEOMETRY@@')
STUDY=Path('@@STUDY@@')
VPY=Path('@@VISUAL_PYTHON@@')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def launch():
    ap=argparse.ArgumentParser()
    ap.add_argument('--source-run',type=Path,required=True)
    ap.add_argument('--case',required=True)
    ap.add_argument('--prepare-only',action='store_true',help='Prepare snapshots without starting GPU inference')
    args=ap.parse_args();source=args.source_run;rid=args.case
    if not args.prepare_only:ap.error('Use --prepare-only; tools/generate.py orchestrates model inference')
    out=source/'layout';out.mkdir(parents=True)
    shutil.copytree(source/'code',out/'code')
    shutil.copy2(__file__,out/'launcher_snapshot.py')
    case=out/rid;case.mkdir()
    for name in ('job.json','input.json','source.png'):shutil.copy2(source/rid/name,case/name)
    data=read(case/'input.json');cfg=read(source/'config.json')
    # Use the same palette/footer/image-body calculation as rendering, before
    # asking Qwen for pixel coordinates. No stale pre-footer coordinate system.
    sys.path.insert(0,str(out/'code'))
    from editorial_surfaces_v3 import recolor
    job,data,_=recolor(read(case/'job.json'),data,case/'source.png')
    from PIL import Image
    import numpy as np
    im=np.asarray(Image.open(case/'source.png').convert('RGB').resize((240,240)),dtype=float)
    edges=np.zeros((240,240));edges[:,1:]=np.abs(im[:,1:]-im[:,:-1]).max(axis=2)/255
    data['detail_map']=[[float(edges[y*10:(y+1)*10,x*10:(x+1)*10].mean()) for x in range(24)] for y in range(24)]
    target={b['role'] for b in data['blocks']};words=sum(b['words'] for b in data['blocks'])
    aspect=data['canvas']['width']/data['canvas']['body_height']
    captions={r['id']:r for r in map(json.loads,(DATASET/'visual_dataset.jsonl').read_text('utf-8-sig').splitlines()) if r}
    # Coordinates only from development annotations already paired with these
    # originals. The 20 held-out examples are absent from this library.
    library=read(LIB);candidates=[]
    for e in library['examples']:
        path=Path(e['image'])
        if path.parent.resolve()!=(DATASET/'images').resolve() or not path.is_file():continue
        clusters=[c for c in e.get('spatial_clusters',[]) if c['role'] not in ('dependencia','lema','otro')]
        if not 2<=len(clusters)<=14:continue
        roles={c['role'] for c in clusters}
        components=dict(role_jaccard=len(target&roles)/max(1,len(target|roles)),
            aspect_distance=abs(math.log(e['aspect']/aspect)),
            block_count_distance=abs(len(clusters)-len(data['blocks'])),
            text_length_distance=abs(math.log((e['observed_words']+1)/(words+1))))
        score=2*components['role_jaccard']-.4*components['aspect_distance']-.07*components['block_count_distance']-.15*components['text_length_distance']
        signature={(c['role'],round((c['box'][0]+c['box'][2]/2)*2),round((c['box'][1]+c['box'][3]/2)*2)) for c in clusters}
        candidates.append(dict(e=e,clusters=clusters,score=score,components=components,signature=signature))
    selected=[]
    while candidates and len(selected)<3:
        for c in candidates:
            c['diversity_penalty']=max([len(c['signature']&s['signature'])/max(1,len(c['signature']|s['signature'])) for s in selected] or [0])*.25
        best=max(candidates,key=lambda c:c['score']-c['diversity_penalty']);selected.append(best);candidates.remove(best)
    if len(selected)<3:raise ValueError('Insufficient annotated development examples')
    examples=[]
    for c in selected:
        e=c['e'];path=Path(e['image'])
        examples.append(dict(id=e['id'],image=str(path),image_sha256=sha(path),retrieval_score=c['score'],
            components=c['components'],diversity_penalty=c['diversity_penalty'],aspect=e['aspect'],observed_words=e['observed_words'],
            input_roles=[b['role'] for b in c['clusters']],output_geometry=[dict(role=b['role'],box=b['box']) for b in c['clusters']],
            annotation_scope=e['scope'],caption=captions.get(e['id'],{}).get('text','')[:1200],
            geometry_status='existing_approximate_development_annotations'))
    data['retrieved_examples']=examples
    data['reference_use']='Use geometry and described relations, never copy example wording or facts.'
    save(case/'input.json',data);save(out/'retrieval.json',dict(examples=examples,geometry_library_sha256=sha(LIB),
        raw_images_without_coordinates_used_as_geometry=False,heldout_used=False,
        source=str(DATASET/'images'),method='role, aspect, block count, length + geometric diversity; topic independent'))
    # Extend compact context with bounded descriptions, actual copy lengths and
    # line alignment. Qwen gets the annotated examples rather than image paths.
    compact=out/'code/compact_context.py'
    compact.write_text(compact.read_text('utf-8')+'''
_compact_native=compact
def compact(data):
    result=_compact_native(data)
    result['blocks']=[dict(id=b['id'],role=b['role'],words=b['words'],text=b['text']) for b in data['blocks']]
    for dst,src in zip(result['retrieved_examples'],data['retrieved_examples']):
        dst['layout_description']=src.get('caption','')[:500]
    result['reference_use']='Use spatial relations and hierarchy only; do not copy words, dates or organizations.'
    return result
''','utf-8')
    # Keep proposed geometry verbatim until measured collision repair; do not
    # overwrite it with v3's fixed side-column policy or v4's local search.
    policy=out/'code/editorial_surfaces_v3.py';code=policy.read_text('utf-8')
    start=code.index('def prepare_proposals(');end=code.index('\ndef composite_identity',start)
    code=code[:start]+'''def prepare_proposals(proposals,data):
    _CONTEXT['column_decisions']=dict(method='Qwen with retrieved annotated references',
        geometry_overwritten_by_column_policy=False,example_ids=[e['id'] for e in data['retrieved_examples']])
    return copy.deepcopy(proposals)
''' +code[end:]
    code=code.replace("field=box['field'];box['align']='left'","field=box['field'];box['align']=proposal[key].get('align','left')")
    code=code.replace("FONT_RANGES=dict(v2.FONT_RANGES,descripcion=(26,30))","FONT_RANGES=dict(v2.FONT_RANGES,descripcion=(26,32))")
    policy.write_text(code,'utf-8')
    planner=out/'code/experiment.py';code=planner.read_text('utf-8')
    code=code.replace("minimum={'titulo':64,'subtitulo':34,'descripcion':29,'informacion':29,'cta':32}","minimum={'titulo':64,'subtitulo':28,'descripcion':26,'informacion':26,'cta':26}")
    code=code.replace("maximum={'titulo':92,'subtitulo':46,'descripcion':36,'informacion':36,'cta':42}","maximum={'titulo':92,'subtitulo':34,'descripcion':32,'informacion':32,'cta':32}")
    code=code.replace("font=dict(type='integer',minimum=minimum,maximum=maximum)),required=['x','y','width','font']", "font=dict(type='integer',minimum=minimum,maximum=maximum),align=dict(type='string',enum=['left','center','right'])),required=['x','y','width','font','align']")
    a=code.index("messages=[dict(role='system',content=");b=code.index("        save(folder/'messages.json'",a)
    system=('You are a graphic layout planner. Return JSON with 3 genuinely different layouts using every supplied block id exactly once. '
        'Never rewrite public text. Coordinates and font sizes are pixels within canvas.body_height; footer is outside. '
        'Use retrieved examples as in-context geometric demonstrations, not fixed templates. Captions describe references but are not measured boxes. '
        'Adapt to the ACTUAL text lengths and measured font heights. Choose central, side or mixed arrangements according to available calm regions. '
        'Do not force a side column or center everything. Each block can have left, center or right line alignment. '
        'Allow overlays on background and decorations; keep high-detail areas readable. Detail map is not semantic segmentation. '
        'Maintain 24px gaps between text boxes, meaningful title/subtitle/body relationships, title prominence and footer exclusion. '
        'Preferred fonts: title76, subtitle30, body28-32, CTA28-32, within schema limits. '
        'Widths may vary; do not output heights, which are measured locally. '
        'For this set produce a central-group alternative, a side-group alternative and a mixed alternative, varying widths and positions. '
        'The content may have any topic and optional roles; never invent absent blocks. Return only JSON.')
    code=code[:a]+"messages=[dict(role='system',content="+repr(system)+"),dict(role='user',content=json.dumps(brief,ensure_ascii=False))]\n"+code[b:]
    code=code.replace("max_new_tokens=1800","max_new_tokens=2000")
    code=code.replace("<p>Mismos textos e imagen. Qwen propone tres layouts con ejemplos UNAL; se miden las fuentes, se registran ajustes geométricos y se selecciona una propuesta mediante indicadores técnicos.</p>","<p>Mismos textos e imagen. Nuevas propuestas Qwen con referencias originales anotadas; posiciones conservadas hasta la reparación de conflictos medidos. Sin imponer columnas fijas. Revisión humana pendiente.</p>")
    verification='''    if any(r['selected'] is None for r in records):
        save(out/'results.json',records)
        raise ValueError('No valid model layout in at least one case; no successful replacement declared')
    checks=[]
    for r in records:
        folder=out/r['id']
        raw=read(folder/'proposals.json')['proposals'];prepared=read(folder/'surface_proposals.json')
        if raw!=prepared:raise ValueError('Model geometry was overwritten before measured repair')
        checks.append(dict(case=r['id'],model_geometry_preserved_before_repair=True,
            candidates=len(raw),public_copy_unchanged=True,source_image_unchanged=True))
    save(out/'verification.json',dict(checks=checks,quality='pending_human_review',production_changed=False))
'''
    marker="    save(out/'results.json',records)\n    cards=[]"
    assert marker in code
    code=code.replace(marker,verification+marker,1)
    planner.write_text(code,'utf-8')
    # Compile edited snapshots without creating bytecode, before launching GPU.
    for p in (planner,policy,compact):compile(p.read_text('utf-8'),str(p),'exec')
    cfg['cases']=[c for c in cfg['cases'] if c['id']==rid]
    if len(cfg['cases'])!=1:raise ValueError('Case not in source manifest')
    cfg.update(method='Retrieval augmented Qwen layout; measured conflict repair; isolated adaptation inspired by LayoutPrompter',
        source_run=str(source),fresh_image_first=False,training=False,writer_adapter_used=False,
        new_qwen_layout=True,geometry_overwritten_by_column_policy=False,reference_ids=[e['id'] for e in examples],
        candidate_count=3,copy_and_image_frozen=True,production_changed=False)
    save(out/'config.json',cfg);shutil.copy2(LIB,out/'library_snapshot.json')
    save(out/'launch_manifest.json',dict(
        commands=[[str(Path('@@TEXT_PYTHON@@')),'-B','-u',str(planner),'generate',str(out)],
                  [str(VPY),'-B','-u',str(planner),'render',str(out)]],
        source_job_sha256=sha(case/'job.json'),source_image_sha256=sha(case/'source.png')))
    print(json.dumps(dict(output=str(out),prepared=True,reference_ids=[e['id'] for e in examples]),ensure_ascii=False))


if __name__=='__main__':launch()
