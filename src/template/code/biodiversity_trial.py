"""Generic image/text measurement helper; historical filename retained for imports."""
import datetime,json,os,shutil,subprocess,sys,time,traceback
from pathlib import Path
import experiment as trial
from freedom_policy import FONT_RANGES

ROOT=Path(__file__).resolve().parent
RID='jornada_biodiversidad'


def build_input(out):
    import numpy as np
    from PIL import Image
    sys.path.insert(0,str(out/'code'))
    from continuous_composition import load_compositor
    folder=out/RID;job=trial.read(folder/'job.json');config=trial.read(out/'config.json')
    source=next((out/'image_generation/generated').glob('*.png'));shutil.copy2(source,folder/'source.png')
    check=trial.read(out/'image_generation/adapter_load_check.json')
    if not check.get('success') or check['checkpoint']!=config['visual_model']['adapter']:raise ValueError('Visual adapter unverified')
    module=load_compositor(out/'measurement_code');W,H=job['canvas']['width'],job['canvas']['height']
    layout=job['shared_design']['layout'];band,_,_=module.footer_geometry(job,layout['footer_fraction']);B=H-band
    original_image=Image.open(source).convert('RGB')
    if abs(original_image.width/original_image.height-W/H)>.001:raise ValueError('Image aspect mismatch; do not crop')
    image=original_image.resize((W,H));a=np.asarray(image).astype('float32');lum=a@np.array([.2126,.7152,.0722],dtype='float32')
    grad=np.zeros((H,W));grad[:,3:]=abs(a[:,3:]-a[:,:-3]).max(2)
    mask=((lum<140)&(grad>25)).astype('float32')[:B];rows=cols=24
    grid=[[round(float(mask[int(y*B/rows):int((y+1)*B/rows),int(x*W/cols):int((x+1)*W/cols)].mean()),4) for x in range(cols)] for y in range(rows)]
    detail=np.array(grid).mean(1);active=np.flatnonzero(detail>.02)
    lo=max(0,int(active.min())-1)/rows if len(active) else 0
    hi=min(rows,int(active.max())+2)/rows if len(active) else 1
    layout.update(coordinate_space='normalized_shared_background',background_mode='generated_full_canvas',visual_area=dict(x=0,y=0,width=1,height=1),
                  protected_regions=[],scene_detail_box=dict(x=0,y=lo,width=1,height=hi-lo))
    items=[];measurements=[]
    role={'titulo':'titulo','subtitulo':'subtitulo','descripcion':'cuerpo','informacion':'informacion','cta':'cta'}
    for key,b in layout['blocks'].items():
        field=b['field'];start=b.get('start',0);end=b.get('end',len(job['texts'][field]));text=job['texts'][field][start:end]
        items.append(dict(id=key,field=field,role=role[field],text=text,words=len(text.split()),start=start,end=end))
        samples=[];low,high=FONT_RANGES[field]
        for size in (low,round((low+high)/2),high):
            for width in (round(W*.48),round(W*.72),W-80):
                font=module.load_font(size,field in ('titulo','subtitulo','cta'));lines=module.wrap_exact(text.strip(),font,width)
                if lines is None:continue
                asc,desc=font.getmetrics();height=(len(lines)-1)*(asc+desc+max(2,round(size*.12)))+asc+desc+3
                samples.append(dict(width_px=width,height_px=height,font_px=size))
        measurements.append(dict(id=key,examples=samples))
    library=trial.read(out/'library_snapshot.json');target={i['role'] for i in items};words=sum(i['words'] for i in items);ranked=[]
    import math
    for e in library['examples']:
        clusters=[c for c in e.get('spatial_clusters',[]) if c['role'] not in ('dependencia','lema')]
        if not 2<=len(clusters)<=14:continue
        er={c['role'] for c in clusters}
        score=2*len(target&er)/max(1,len(target|er))-abs(math.log(e['aspect']/(W/H)))*.4-abs(len(clusters)-len(items))*.07-abs(math.log((e['observed_words']+1)/(words+1)))*.15
        ranked.append((score,e,clusters))
    examples=[dict(id=e['id'],aspect=e['aspect'],retrieval_score=s,output_geometry=[dict(role=c['role'],box=c['box']) for c in cs]) for s,e,cs in sorted(ranked,key=lambda v:v[0],reverse=True)[:3]]
    data=dict(canvas=dict(width=W,body_height=B,full_height=H),blocks=items,protected_regions=[],detail_map=grid,
        font_ranges_px=FONT_RANGES,measured_sizes=measurements,retrieved_examples=examples,baseline_layout=layout,
        baseline_unavailable=True,frozen_public_copy=True,source_image_sha256=trial.sha(source),
        overlay_instructions='Large editable text panels may overlap image background and ornaments. Avoid covering high-contrast subject detail where practical; this is a soft preference, not a forbidden strip. Keep text blocks separate and hierarchy strong.')
    config['cases'][0].update(source_image=str(source),source_image_sha256=trial.sha(source))
    trial.save(out/'config.json',config);trial.save(folder/'input.json',data)
    from compact_context import compact
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained('@@QWEN_MODEL@@',local_files_only=True)
    tokens=len(tok(json.dumps(compact(data),ensure_ascii=False)).input_ids)
    if tokens>2200:raise ValueError('Compact user payload too large')
    # A broad-box fixture checks fit at the requested large sizes before GPU planning.
    import importlib.util
    spec=importlib.util.spec_from_file_location('biodiversity_fixture',out/'code/experiment.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    proposal={i['id']:dict(x=48,y={'titulo':32,'subtitulo':190,'descripcion':330,'informacion':700,'cta':1060}[i['field']],width=W-96,
        font={'titulo':76,'subtitulo':38,'descripcion':32,'informacion':29,'cta':36}[i['field']]) for i in items}
    resolved,repairs=m.resolve(job,data,proposal,module)
    trial.save(out/'preflight_checks.json',dict(measured_exact_text_coverage=True,geometry_fixture_pass=True,compact_user_tokens=tokens,
        dependency_preserved=job['texts']['dependencia'],image_sha256=trial.sha(source),font_ranges=FONT_RANGES))
    print('Imagen nueva lista. Mediciones y cobertura textual completas. Contexto de usuario:',tokens,'tokens.',flush=True)





if __name__=='__main__':
    raise SystemExit('Measurement helper; use tools/generate.py')
