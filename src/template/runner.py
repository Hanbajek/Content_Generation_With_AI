"""Sequential current pipeline: copy, PixArt image, layout and publication."""
import argparse
import copy
import datetime
import hashlib
import html
import json
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

STUDY = Path('@@STUDY@@')
VPY = Path('@@VISUAL_PYTHON@@')
TPY = Path('@@TEXT_PYTHON@@')
PROJECT = Path('@@PROJECT_DATA@@')


def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), 'utf-8')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()




def stage(folder, name, python, script, args, timeout):
    marker = folder / (name + '.completed.json')
    if marker.exists():
        print('CONSERVAR ETAPA:', name, flush=True)
        return
    cmd = [str(python), '-X', 'utf8', '-B', '-u', str(script), *map(str, args)]
    save(folder / (name + '.command.json'), dict(command=cmd, timeout=timeout))
    print('\nETAPA:', name, '\n', subprocess.list2cmdline(cmd), flush=True)
    started = time.perf_counter()
    # Stream all child output into both the visible PowerShell and stage log.
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1'))
    import threading
    def stream():
        with (folder / (name+'.log')).open('w',encoding='utf-8') as f:
            for line in proc.stdout:
                print(line,end='',flush=True);f.write(line);f.flush()
    thread=threading.Thread(target=stream,daemon=True);thread.start()
    try:
        code=proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True)
        raise RuntimeError(name+': tiempo agotado; registros conservados')
    finally:
        thread.join(timeout=10)
    if code:raise RuntimeError(name+': código '+str(code))
    save(marker, dict(seconds=time.perf_counter()-started, completed=True))


def prompt_image(out, folder):
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
    import transformers.tokenization_utils as legacy
    from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    if not hasattr(legacy,'PreTrainedTokenizerBase'):legacy.PreTrainedTokenizerBase=PreTrainedTokenizerBase
    from lmformatenforcer import JsonSchemaParser
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    model_id='@@QWEN_MODEL@@'
    tok=AutoTokenizer.from_pretrained(model_id,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(model_id,local_files_only=True,device_map={'':0},torch_dtype=torch.float16,quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16,bnb_4bit_use_double_quant=True))
    model.eval();torch.manual_seed(20261117)
    messages=[dict(role='system',content='You are a university editorial art director. Write ONE English image-generation prompt of about 80-110 words, based only on the supplied topic and purpose. Invent an appealing visual interpretation, not event facts. Use a coherent editorial illustration with adult university participants or symbolic objects appropriate to the subject, an integrated decorative background and a harmonious palette. One continuous environment, never collage, separate photographs, picture panels or split scenes. Let calm regions and decorative forms coexist naturally for later editable text. No readable letters, numbers, signs, captions, logos, certificates, event details or depictions of a specific unconfirmed institutional building. Do not place text in the generated image. Return JSON with prompt only.'),dict(role='user',content=json.dumps(dict(request=read(folder/'entrada.json'),copy=read(folder/'texto.json')['contenido_generado']),ensure_ascii=False))]
    schema=dict(type='object',properties=dict(prompt=dict(type='string')),required=['prompt'],additionalProperties=False)
    save(folder/'visual_prompt_messages.json',messages)
    x=tok(tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False),return_tensors='pt').to(model.device)
    with torch.inference_mode():
        y=model.generate(**x,max_new_tokens=420,do_sample=True,temperature=.65,top_p=.9,prefix_allowed_tokens_fn=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(schema)),pad_token_id=tok.eos_token_id)
    raw=tok.decode(y[0,x['input_ids'].shape[1]:],skip_special_tokens=True)
    (folder/'visual_prompt_raw.txt').write_text(raw,'utf-8')
    value=json.loads(raw)
    if not value.get('prompt'):raise ValueError('Dirección visual vacía')
    request=dict(prompt=value['prompt'],negative_prompt='text, letters, numbers, logo, watermark, collage, split screen, separate pictures, disjoint scenes, deformed anatomy, extra limbs, blurry',width=768,height=960,seed=42)
    (folder/'image_prompts.jsonl').write_text(json.dumps(request,ensure_ascii=False)+'\n','utf-8')


def job(out, folder):
    old=read(out/'style_scaffold.json');data=read(folder/'entrada.json');draft=read(folder/'texto.json')['contenido_generado']
    # Retain only scaffold geometry/styles and the existing identity resource;
    # discard old topic, old historical retrieval and old generated statements.
    j={k:copy.deepcopy(old[k]) for k in ('schema_version','canvas','identity_resource','editorial_style','shared_design','background_effects','composition_engine','visual_integration_policy') if k in old}
    j['demo']=False
    texts={k:str(draft.get(k) or '').strip() for k in ('titulo','subtitulo','descripcion','cta')}
    if draft.get('lema'):
        texts['descripcion']=(texts['descripcion']+'\n'+str(draft['lema'])).strip()
    public=' '.join(texts.values()).casefold()
    logistics=[]
    for key,label in [('fecha','Fecha'),('hora','Hora'),('lugar','Lugar')]:
        if data.get(key) and str(data[key]).casefold() not in public:logistics.append(label+': '+data[key])
    texts.update(informacion='\n'.join(logistics),dependencia=str(data.get('dependencia') or ''))
    j.update(texts=texts,datos_confirmados=data,editorial_brief=dict(status='draft',content_contract=data['brief_editorial']['content_contract']),provenance_current_trial=dict(source_request=str(folder/'entrada.json'),source_draft=str(folder/'texto.json'),new_image=True))
    shared=j['shared_design'];layout=shared['layout']
    shared.pop('allocation',None)
    shared['composition']=dict(title_flow='continuous',body_distribution='grouped',reading_path='adaptive')
    prototypes={b['field']:copy.deepcopy(b) for b in layout['blocks'].values()}
    blocks={};panels=[]
    for field in ('titulo','subtitulo','descripcion','informacion','cta'):
        if not texts.get(field):continue
        key=field+'_actual';b=copy.deepcopy(prototypes.get(field,prototypes['descripcion']));b.update(field=field,start=0,end=len(texts[field]));blocks[key]=b
        # Title and action retain panels; other surfaces are selected later by
        # the inherited contrast policy from the actual image.
        original=next((p for p in layout['panels'] if any(layout['blocks'][k]['field']==field for k in p['fields'] if k in layout['blocks'])),None)
        if original:panels.append(dict(copy.deepcopy(original),fields=[key]))
    layout.update(blocks=blocks,panels=panels,reading_order=list(blocks),lines=[])
    scene=folder/'pieza';scene.mkdir(exist_ok=True)
    save(scene/'job.json',j)
    cfg=read(out/'config.json');cfg.update(cases=[dict(id='pieza',source_job=str(scene/'job.json'),source_job_sha256=sha(scene/'job.json'))],visual_model=read(out/'visual_backend.json'),fresh_text_generation=True,new_image_generation=True)
    save(folder/'config.json',cfg)


def measure(out, folder):
    sys.path.insert(0,str(folder/'code'))
    import editorial_surfaces_v3 as surfaces
    source=next((folder/'image_generation/generated').glob('*.png'))
    surfaces._CONTEXT.update(image_path=str(source),column_decisions=dict(stage='measurement_fixture'))
    import biodiversity_trial as helper
    helper.RID='pieza';helper.build_input(folder)


def install_groups(folder):
    path=folder/'layout/code/experiment.py';text=path.read_text('utf-8')
    shutil.copy2(folder/'code/space_groups_v2.py',path.parent/'space_groups_v2.py')
    anchor='from freedom_policy import install as install_freedom'
    text=text.replace(anchor,'from space_groups_v2 import install as install_groups\ninstall_groups(globals())\n'+anchor,1)
    loop='        for i,proposal in enumerate(proposals,1):'
    text=text.replace(loop,loop+"\n            data['_proposal_index']=i-1",1)
    anchor='install_surfaces(globals())'
    text=text.replace(anchor,anchor+'\nfrom space_groups_v2 import install_rank\ninstall_rank(globals())',1)
    compile(text,str(path),'exec');path.write_text(text,'utf-8')
    surface=path.parent/'editorial_surfaces_v3.py'
    surface.write_text(surface.read_text('utf-8').replace("box['align']=proposal[key].get('align','left')","box['align']=box.get('align',proposal[key].get('align','left'))"),'utf-8')


def gallery(out):
    cards=[];results=[]
    for case in read(out/'seleccion.json'):
        folder=out/case['id'];state=read(folder/'status.json') if (folder/'status.json').exists() else dict(status='pending')
        result=dict(id=case['id'],topic=case['topic'],**state);results.append(result)
        body='<p>'+html.escape(state['status'])+'</p>'
        if (folder/'tipografia/revision.html').exists():body+='<p><a href="'+(folder/'tipografia/revision.html').as_uri()+'">COMPARAR TRATAMIENTOS TIPOGRÁFICOS</a></p>'
        if (folder/'layout/results.json').exists():
            for row in read(folder/'layout/results.json'):
                if row.get('selected'):
                    src=folder/'layout'/row['id']/row['selected']['preview']
                    body+='<a href="'+src.as_uri()+'"><img src="'+src.as_uri()+'"></a>'
        if (folder/'comparacion_textual.json').exists():
            comparison=read(folder/'comparacion_textual.json')
            body+='<p>Texto idéntico al evaluado: '+str(comparison['identical_response'])+'.</p>'
        if state.get('error'):body+='<pre>'+html.escape(state['error'])+'</pre>'
        for name in ('layout/revision.html','texto/revision.html','comparacion_textual.json','status.json'):
            if (folder/name).exists():body+='<p><a href="'+(folder/name).as_uri()+'">'+html.escape(name)+'</a></p>'
        cards.append('<article><h2>'+html.escape(case['id']+' · '+case['topic'])+'</h2>'+body+'</article>')
    save(out/'resultados_lote.json',results)
    (out/'revision.html').write_text('<!doctype html><meta charset="utf-8"><title>Prueba de tipografía recuperada · contraste RAGAS</title><style>body{font:16px/1.6 system-ui;background:#edf2f1;color:#203e42;margin:32px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:24px}article{background:white;padding:24px;border-radius:12px}img{width:100%}pre{white-space:pre-wrap}</style><h1>Prueba de tipografía recuperada · composiciones completas</h1><p>PixArt adaptado. Redacción e imagen nuevas; revisión visual pendiente. Las métricas previas solo corresponden al texto evaluado anteriormente. Se muestran todos los casos, incluidos los que presenten incidencias.</p><main>'+''.join(cards)+'</main>','utf-8')


def run(out):
    import psutil
    lock=STUDY/'cola.lock';owned=False;started=time.perf_counter()
    try:
        for name,expected in read(out/'protocolo.json')['files_sha256'].items():
            if sha(out/name)!=expected:raise ValueError('Fuente congelada modificada: '+name)
        while lock.exists():
            owner=read(lock)
            if not psutil.pid_exists(int(owner['pid'])):
                lock.unlink();break
            print('GPU ocupada; lote en espera:',owner,flush=True);time.sleep(30)
        with lock.open('x',encoding='utf-8') as f:json.dump(dict(pid=os.getpid(),output=str(out)),f)
        owned=True
        gallery(out)
        for index,case in enumerate(read(out/'seleccion.json'),1):
            folder=out/case['id'];folder.mkdir(exist_ok=True)
            if (folder/'status.json').exists():continue
            save(out/'estado.json',dict(status='running',current=case['id'],position=index,total=len(read(out/'seleccion.json'))))
            print('\nPIEZA',index,'/1',case['id'],case['topic'],flush=True)
            case_start=time.perf_counter()
            try:
                if not (folder/'code').exists():shutil.copytree(out/'code',folder/'code')
                for name in ('library_snapshot.json','visual_backend.json'):shutil.copy2(out/name,folder/name)
                save(folder/'entrada.json',case['data'])
                stage(folder,'01_redaccion',TPY,out/'productor/generar.py',['--input',folder/'entrada.json','--output-dir',folder/'texto'],960)
                product=read(folder/'texto/producto_disponible.json')
                if not product.get('contenido_generado'):raise RuntimeError('Sin redacción recuperable; solicitud conservada, no se fabrica texto sustituto.')
                save(folder/'texto.json',product)
                draft=product['contenido_generado'];new='\n'.join(draft.get(k) or '' for k in ('titulo','subtitulo','descripcion','cta','lema')).strip()
                save(folder/'comparacion_textual.json',dict(id=case['id'],previous_response=case['previous_response'],current_response=new,identical_response=new==case['previous_response'],previous_metrics=case['previous_metrics'],metrics_apply_to_new_response=new==case['previous_response']))
                job(out,folder)
                stage(folder,'02_direccion_visual',TPY,out/'runner.py',['prompt',out,folder],600)
                stage(folder,'03_imagen_pixart',VPY,folder/'code/generate_backend.py',['--backend-config',folder/'visual_backend.json','--prompt-file',folder/'image_prompts.jsonl','--output-dir',folder/'image_generation'],1800)
                stage(folder,'04_medicion',VPY,out/'runner.py',['measure',out,folder],240)
                if not (folder/'layout').exists():
                    stage(folder,'05_referencias',VPY,folder/'code/prepare_layout.py',['--source-run',folder,'--case','pieza','--prepare-only'],240)
                    install_groups(folder)
                stage(folder,'06_planificador',TPY,folder/'layout/code/experiment.py',['generate',folder/'layout'],900)
                stage(folder,'07_compositor',VPY,folder/'layout/code/experiment.py',['render',folder/'layout'],300)
                stage(folder,'08_tipografia_recuperada',VPY,out/'probar_tipografia_recuperada.py',['style',out,folder],360)
                rows=read(folder/'layout/results.json');complete=all(x.get('selected') for x in rows)
                save(folder/'status.json',dict(status='completed_pending_visual_review' if complete else 'composition_unresolved',seconds=time.perf_counter()-case_start,text_status=product['status'],review='pending_human'))
            except Exception as exc:
                print(traceback.format_exc(),flush=True)
                save(folder/'status.json',dict(status='failed_with_artifacts_preserved',error=str(exc),seconds=time.perf_counter()-case_start))
            gallery(out)
        states=read(out/'resultados_lote.json')
        save(out/'estado.json',dict(status='finished',total=len(read(out/'seleccion.json')),completed=sum(x['status']=='completed_pending_visual_review' for x in states),seconds=time.perf_counter()-started,visual_review='pending'))
        os.startfile(out/'revision.html')
    except Exception as exc:
        print(traceback.format_exc(),flush=True);save(out/'estado.json',dict(status='stopped',error=str(exc)))
    finally:
        if owned and lock.exists() and read(lock).get('pid')==os.getpid():lock.unlink()
        command="[System.Media.SystemSounds]::Asterisk.Play();$w=New-Object -ComObject WScript.Shell;$w.Popup('Termino o se detuvo el lote de Prueba de tipografía recuperada. Revisar estado.json y revision.html en "+str(out)+"',30,'Contraste RAGAS - PixArt',64)|Out-Null"
        subprocess.Popen(['powershell.exe','-NoProfile','-Command',command],creationflags=subprocess.CREATE_NO_WINDOW)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['run','prompt','measure']);p.add_argument('out',nargs='?',type=Path);p.add_argument('folder',nargs='?',type=Path);a=p.parse_args()
    if a.mode=='run':run(a.out)
    elif a.mode=='prompt':prompt_image(a.out,a.folder)
    elif a.mode=='measure':measure(a.out,a.folder)
