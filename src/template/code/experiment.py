"""Isolated LayoutPrompter-inspired placement study, not a paper reproduction.

Frozen copy/image; retrieved UNAL geometric exemplars; Qwen layout proposals;
font measurement, bounded positional repair, ranking, and paired rendering.
"""
import copy, datetime, hashlib, html, json, math, os, shutil, subprocess, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIBRARY = Path('@@GEOMETRY@@')
STUDY = Path('@@STUDY@@')
TEXT_PY = Path('@@TEXT_PYTHON@@')
VISUAL_PY = Path('@@VISUAL_PYTHON@@')

def read(p): return json.loads(Path(p).read_text('utf-8-sig'))
def save(p, value):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def generate(out):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    import transformers.tokenization_utils as legacy
    from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    if not hasattr(legacy,'PreTrainedTokenizerBase'): legacy.PreTrainedTokenizerBase=PreTrainedTokenizerBase
    from lmformatenforcer import JsonSchemaParser
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    print('Cargando Qwen3-4B NF4: planificador base, sin adaptador de redaccion.',flush=True)
    tok=AutoTokenizer.from_pretrained('@@QWEN_MODEL@@',local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained('@@QWEN_MODEL@@',local_files_only=True,device_map={'':0},
        torch_dtype=torch.float16,quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16,bnb_4bit_use_double_quant=True))
    model.eval(); torch.manual_seed(20261108)
    for case in read(out/'config.json')['cases']:
        folder=out/case['id']; data=read(folder/'input.json'); W=data['canvas']['width']; B=data['canvas']['body_height']
        if (folder/'proposals.json').exists():
            print('CONSERVADO: propuestas completas previas de',case['id'],flush=True)
            continue
        props={}
        for item in data['blocks']:
            minimum={'titulo':64,'subtitulo':34,'descripcion':29,'informacion':29,'cta':32}[item['field']]
            maximum={'titulo':92,'subtitulo':46,'descripcion':36,'informacion':36,'cta':42}[item['field']]
            props[item['id']]=dict(type='object',properties=dict(x=dict(type='integer',minimum=32,maximum=W-180),
                y=dict(type='integer',minimum=24,maximum=B-60),width=dict(type='integer',minimum=180,maximum=W-64),
                font=dict(type='integer',minimum=minimum,maximum=maximum)),required=['x','y','width','font'],additionalProperties=False)
        proposal=dict(type='object',properties=props,required=list(props),additionalProperties=False)
        schema=dict(type='object',properties=dict(proposals=dict(type='array',items=proposal,minItems=3,maxItems=3)),required=['proposals'],additionalProperties=False)
        from compact_context import compact
        brief=compact(data)
        messages=[dict(role='system',content='You are a graphic layout planner. Return ONLY JSON with 3 DISTINCT harmonious layouts. Never write or alter text. Every existing block id must appear once per layout. Positions and widths are pixels on canvas body, NOT normalized. The reserved footer is outside body. Image overlays are allowed; there is no forbidden full-width band. Use detail_map_6x6_percent (6x6 contrast-density summary) as a SOFT preference: place large panels on calmer areas where practical, allow backgrounds and decorations underneath. Do not make blocks smaller merely to avoid image overlap. Use the supplied measured sizes to anticipate wrapping. Keep 24px between panels. Title dominates at the top; subtitle belongs near its explanatory body. CTA must remain clearly readable at 32-42px. Prefer title 76-90px, subtitle 38-44px, body 32-36px. Use wide blocks up to canvas minus margins instead of a narrow central column. Each proposal must differ in BOTH widths and positions. These numeric font limits must be respected. Preserve a clear reading path, balanced spacing and usable text widths. Examples illustrate UNAL geometry, not templates to copy. Do not invent absent blocks. Avoid placing all blocks in identical full-width rows. Heights will be measured with the real font; do not output height.'),dict(role='user',content=json.dumps(brief,ensure_ascii=False))]
        save(folder/'messages.json',messages); save(folder/'schema.json',schema)
        prompt=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
        inputs=tok(prompt,return_tensors='pt').to(model.device)
        if inputs.input_ids.shape[1]>3000:raise ValueError('Layout context exceeds the 3000-token budget; no expensive inference started')
        print('Contexto compacto:',inputs.input_ids.shape[1],'tokens',flush=True)
        callback=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(schema)); last=[0.]
        def progress(batch,ids):
            if time.monotonic()-last[0]>20:
                print(case['id'], 'tokens de layout:',len(ids)-inputs.input_ids.shape[1],flush=True);last[0]=time.monotonic()
            return callback(batch,ids)
        started=time.perf_counter()
        with torch.inference_mode(): output=model.generate(**inputs,max_new_tokens=1800,do_sample=True,temperature=.65,top_p=.9,prefix_allowed_tokens_fn=progress)
        raw=tok.decode(output[0][inputs.input_ids.shape[1]:],skip_special_tokens=True)
        (folder/'raw.txt').write_text(raw,encoding='utf-8')
        value=json.loads(raw)
        if len(value['proposals'])!=3: raise ValueError('Incomplete proposal set')
        save(folder/'proposals.json',value)
        save(folder/'generation.json',dict(seconds=time.perf_counter()-started,input_tokens=inputs.input_ids.shape[1],output_tokens=output.shape[1]-inputs.input_ids.shape[1]))
        print('Propuestas guardadas:',case['id'],flush=True)

def intersect(a,b):
    return max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))

def resolve(job,data,proposal,module):
    W=data['canvas']['width'];B=data['canvas']['body_height']; old=data['baseline_layout']; blocks={}; occupied=[]; repairs=[]
    protected=[(p['x']*W,p['y']*B,p['width']*W,p['height']*B) for p in data['protected_regions']]
    # Semantic reading priority; public text/spans remain exactly fixed.
    items=sorted(data['blocks'],key=lambda e: ['titulo','subtitulo','descripcion','informacion','cta'].index(e['field']))
    for item in items:
        p=proposal[item['id']]; width=min(p['width'],W-80);size=p['font'];bold=item['field'] in ('titulo','subtitulo','cta')
        font=module.load_font(size,bold); lines=module.wrap_exact(item['text'].strip(),font,width)
        if lines is None: raise ValueError('An intact word exceeds proposed width')
        a,d=font.getmetrics();height=(len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+3
        if height>B-48: raise ValueError('Proposed block taller than available body')
        desired=(p['x'],p['y']); candidates=[]
        xs={32,W-width-32,max(32,min(p['x'],W-width-32))}
        xs.update(range(32,max(33,W-width-31),24))
        ys={24,B-height-24,max(24,min(p['y'],B-height-24))}
        ys.update(range(24,max(25,int(B-height-23)),16))
        for x in xs:
            for y in ys:
                rect=(x-8,y-6,width+16,height+12)
                if rect[0]<16 or rect[1]<12 or rect[0]+rect[2]>W-16 or rect[1]+rect[3]>B-12:continue
                if any(intersect(rect,r)>0 for r in protected):continue
                if any(intersect((rect[0]-8,rect[1]-8,rect[2]+16,rect[3]+16),r)>0 for r in occupied):continue
                if item['field']=='titulo' and y>B*.3:continue
                distance=math.hypot((x-desired[0])/W,(y-desired[1])/B)
                # Prefer model position, with weak shared-edge alignment.
                align=min([abs(x-r[0]-8)/W for r in occupied]+[0.]) if not occupied else min(abs(x-r[0]-8)/W for r in occupied)
                candidates.append((distance+.05*align,x,y,rect))
        if not candidates:raise ValueError('No safe placement at model-proposed width/font without changing copy')
        _,x,y,rect=min(candidates)
        occupied.append(rect);repairs.append(dict(id=item['id'],model_xy=list(desired),resolved_xy=[x,y],displacement_px=round(math.hypot(x-desired[0],y-desired[1]),2)))
        previous=next(b for b in old['blocks'].values() if b['field']==item['field'] and b.get('start',0)==item['start'])
        block=copy.deepcopy(previous);block.update(field=item['field'],start=item['start'],end=item['end'],x=x/W,y=y/B,width=width/W,height=height/B,min_font=size,max_font=size,bold=bold)
        blocks[item['id']]=block
    # Preserve panel colors and per-block foreground, but fit panels to new geometry.
    panels=[]
    for key,b in blocks.items():
        previous=next((p for p in old.get('panels',[]) if key in p['fields']),None)
        if previous:
            p=copy.deepcopy(previous);p.update(x=b['x']-8/W,y=b['y']-6/B,width=b['width']+16/W,height=b['height']+12/B,fields=[key]);panels.append(p)
    result=copy.deepcopy(old);result.update(blocks=blocks,panels=panels,reading_order=sorted(blocks,key=lambda k:(round(blocks[k]['y']*B/24),blocks[k]['x'])),layout_family='layoutprompter_inspired_model_positions',content_budget=dict(frozen_text=True,new_image=False,method='Qwen geometry plus measured heights and bounded positional repair'))
    module.validate_geometry(result);module.validate_text_coverage(job,result)
    return result,repairs

def metrics(layout,data,repairs):
    W=data['canvas']['width'];B=data['canvas']['body_height']; bs=list(layout['blocks'].values())
    alignment=sum(min([min(abs(b['x']-c['x']),abs(b['x']+b['width']-c['x']-c['width'])) for c in bs if c is not b] or [0]) for b in bs)/len(bs)
    areas=[b['width']*b['height'] for b in bs]; total=sum(areas)
    cx=sum((b['x']+b['width']/2)*a for b,a in zip(bs,areas))/total
    imbalance=abs(cx-.5)*2
    distances=[r['displacement_px']/math.hypot(W,B) for r in repairs]
    repair=sum(distances)/max(1,len(distances))
    score=.45*alignment+.25*imbalance+.30*repair
    return dict(score_lower_is_better=score,alignment_proxy=alignment,horizontal_mass_imbalance=imbalance,mean_repair_fraction=repair,
                text_box_area_fraction=total,geometry_pass=True,text_complete=True,unwanted_overlap_count=0,
                note='Custom technical proxies; NOT RAGAS, paper scores, institutional fidelity, or aesthetic approval.')

def render(out):
    sys.path.insert(0,str(out/'code'))
    import ornaments_on_scene as ornaments
    from continuous_composition import sha as fingerprint, NATIVE
    from test_reference_integration import render_reference
    original_hash=fingerprint(NATIVE); records=[]
    for case in read(out/'config.json')['cases']:
        folder=out/case['id']; job=read(folder/'job.json');data=read(folder/'input.json')
        from editorial_surfaces_v3 import recolor
        job,data,color_evidence=recolor(job,data,folder/'source.png')
        save(folder/'palette_decision.json',color_evidence)
        save(folder/'job_recomposed.json',job)
        from editorial_surfaces_v3 import prepare_proposals
        proposals=prepare_proposals(read(folder/'proposals.json')['proposals'],data); candidates=[]
        save(folder/'surface_proposals.json',proposals)
        if not data.get('baseline_unavailable'):
            save(folder/'baseline_metrics.json',metrics(data['baseline_layout'],data,[]))
        for i,proposal in enumerate(proposals,1):
            dest=folder/f'candidate_{i:02}';dest.mkdir()
            try:
                holder={}
                def proposed_layout(j,image,module):
                    layout,repair=resolve(j,data,proposal,module);holder.update(layout=layout,repair=repair);return layout
                ornaments.panel_layout=proposed_layout;ornaments.render_ornaments=render_reference
                module=ornaments.install(dest/'code')
                report=module.compose(job,folder/'source.png',job['shared_design']['layout'],dest/'piece')
                m=metrics(holder['layout'],data,holder['repair'])
                save(dest/'repairs.json',holder['repair']);save(dest/'metrics.json',m)
                record=dict(candidate=i,status='technical_pass_pending_human_review',metrics=m,preview=f'candidate_{i:02}/piece/preview.png')
                candidates.append(record)
            except Exception as exc:
                record=dict(candidate=i,status='rejected_geometry',error=str(exc),traceback=traceback.format_exc())
            save(dest/'result.json',record)
            print(case['id'],i,record['status'],flush=True)
        best=min(candidates,key=lambda r:r['metrics']['score_lower_is_better']) if candidates else None
        assert sha(folder/'source.png')==case['source_image_sha256']
        assert sha(Path(case['source_job']))==case['source_job_sha256']
        save(folder/'result.json',dict(selected=best,valid_candidates=len(candidates),public_copy_unchanged=True,source_image_unchanged=True,
            baseline_in_ranking=False,no_valid_candidate_means_no_replacement=True))
        records.append(dict(id=case['id'],selected=best))
    assert fingerprint(NATIVE)==original_hash
    save(out/'results.json',records)
    cards=[]
    for r in records:
        rid=r['id']; chosen=r['selected']
        fresh=read(out/'config.json').get('fresh_image_first',False)
        baseline_missing=read(out/rid/'input.json').get('baseline_unavailable',False)
        left_label='Imagen nueva antes de ubicar textos' if fresh else 'Composición anterior'
        left_src='source.png' if fresh else 'baseline/preview.png'
        baseline_link=('<p><a href="'+rid+'/baseline/preview.png">Ver método anterior sobre esta misma imagen</a></p>' if fresh and not baseline_missing else '')
        cards.append('<section><h2>'+html.escape(rid.replace('_',' ').title())+'</h2><div class="pair"><article><h3>'+left_label+'</h3><img src="'+rid+'/'+left_src+'">'+baseline_link+'</article><article><h3>Propuesta del planificador</h3>'+('<img src="'+rid+'/'+chosen['preview']+'"><p>Candidato '+str(chosen['candidate'])+' · <a href="'+rid+'/candidate_'+str(chosen['candidate']).zfill(2)+'/piece/composicion.svg">SVG</a></p>' if chosen else '<p>Ninguna propuesta superó la comprobación geométrica. No se presenta una alternativa como exitosa.</p>')+'</article></div><details><summary>Todas las propuestas y evidencias</summary><a href="'+rid+'/input.json">Ejemplos recuperados y textos congelados</a> · <a href="'+rid+'/raw.txt">Salida original de Qwen</a> · <a href="'+rid+'/result.json">Selección</a>'+''.join('<p><a href="'+rid+'/candidate_'+str(i).zfill(2)+'/result.json">Candidato '+str(i)+'</a></p>' for i in range(1,4))+'</details></section>')
    (out/'revision.html').write_text('<!doctype html><meta charset="utf-8"><title>Armonía de bloques · prueba aislada</title><style>body{font:17px/1.6 system-ui;color:#16394d;background:#eef3f6;margin:32px auto;max-width:1450px;padding:0 24px}section,header{background:white;border-radius:16px;padding:24px;margin:24px 0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:22px}img{width:100%;height:auto}h1,h2,h3{line-height:1.2}a{color:#036b93}@media(max-width:700px){.pair{grid-template-columns:1fr}}</style><header><h1>Ubicación armoniosa de bloques</h1><p>Mismos textos e imagen. Qwen propone tres layouts con ejemplos UNAL; se miden las fuentes, se registran ajustes geométricos y se selecciona una propuesta mediante indicadores técnicos.</p><p><strong>Requiere revisión visual.</strong> Adaptación inspirada en LayoutPrompter; no reproducción del paper ni calidad estética demostrada. Las referencias y la protección de escena tienen geometría aproximada. Los errores previos de redacción e imagen permanecen congelados.</p><a href="config.json">Configuración</a> · <a href="results.json">Resultados</a></header>'+''.join(cards),encoding='utf-8')



from freedom_policy import install as install_freedom
install_freedom(globals())

from editorial_surfaces_v3 import install as install_surfaces
install_surfaces(globals())



if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='generate':generate(Path(sys.argv[2]))
    elif mode=='render':render(Path(sys.argv[2]))
    else:raise SystemExit('Use generate or render')
