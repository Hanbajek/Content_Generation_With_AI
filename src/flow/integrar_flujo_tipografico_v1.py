"""Isolated full pipeline: free prompt, writer, PixArt, RAG style+geometry, SVG."""
import argparse, copy, datetime, hashlib, html, importlib.util, json, os, shutil, sys, zipfile
from pathlib import Path

SOURCE=Path('@@TEMPLATE@@')
LIB=Path('@@TYPOGRAPHY@@')
VPY=Path('@@VISUAL_PYTHON@@')
TPY=Path('@@TEXT_PYTHON@@')
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def module(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def setup(custom_prompt=None,start=False):
    out=Path('@@RUNS@@')/datetime.datetime.now().strftime('%Y%m%d_%H%M%S');out.mkdir(parents=True)
    for name in ('code','productor','recursos','native_compositor'):shutil.copytree(SOURCE/name,out/name,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('config.json','visual_backend.json','library_snapshot.json','style_scaffold.json','typography_reference.py'):shutil.copy2(SOURCE/name,out/name)
    for src,name in [(Path(__file__),'integrar_flujo_tipografico_v1.py'),(Path(__file__).parent/'automatic_typography.py','automatic_typography.py')]:shutil.copy2(src,out/name)
    shutil.copy2(out/'automatic_typography.py',out/'code/automatic_typography.py');shutil.copy2(out/'typography_reference.py',out/'code/typography_reference.py')
    refs=out/'typography_library';refs.mkdir()
    for name in ('catalogo_atributos.json','taxonomia.json','manifest.json'):shutil.copy2(LIB/name,refs/name)
    for base in ('code','productor','native_compositor'):
        for p in (out/base).rglob('*.py'):
            text=p.read_text('utf-8-sig').replace(SOURCE.as_posix(),out.as_posix()).replace(str(SOURCE),str(out))
            compile(text,str(p),'exec');p.write_text(text,'utf-8')
    runner=(SOURCE/'runner.py').read_text('utf-8').replace(SOURCE.as_posix(),out.as_posix()).replace(str(SOURCE),str(out))
    needle="                save(folder/'entrada.json',case['data'])"
    runner=runner.replace(needle,"                stage(folder,'00_interpretar_prompt',TPY,out/'integrar_flujo_tipografico_v1.py',['interpret',out,folder],360)\n                case['data']=read(folder/'entrada.json')\n"+needle,1)
    needle="                stage(folder,'06_planificador'"
    runner=runner.replace(needle,"                stage(folder,'05b_referencias_tipograficas',VPY,out/'integrar_flujo_tipografico_v1.py',['prepare',out,folder],120)\n"+needle,1)
    runner=runner.replace("stage(folder,'08_tipografia_recuperada',VPY,out/'probar_tipografia_recuperada.py',['style',out,folder],360)","stage(folder,'08_exportar_entrega',VPY,out/'integrar_flujo_tipografico_v1.py',['publish',out,folder],120)")
    needle="                if not product.get('contenido_generado'):raise RuntimeError('Sin redacción recuperable; solicitud conservada, no se fabrica texto sustituto.')"
    replacement="                if not product.get('contenido_generado'):\n                    stage(folder,'01b_recuperacion_acotada',TPY,out/'integrar_flujo_tipografico_v1.py',['recover',out,folder],360)\n                    product=read(folder/'texto/producto_recuperado_acotado.json')\n                if not product.get('contenido_generado'):raise RuntimeError('Sin redacción recuperable; artefactos conservados.')"
    assert needle in runner;runner=runner.replace(needle,replacement,1)
    runner=runner.replace("if (folder/'tipografia/revision.html').exists():body+='<p><a href=\"'+(folder/'tipografia/revision.html').as_uri()+'\">COMPARAR TRATAMIENTOS TIPOGRÁFICOS</a></p>'", "if (folder/'entrega/revision.html').exists():body+='<p><a href=\"'+(folder/'entrega/revision.html').as_uri()+'\">VER PROPUESTAS Y DESCARGAR PNG / SVG EDITABLE</a></p>'")
    compile(runner,str(out/'runner.py'),'exec');(out/'runner.py').write_text(runner,'utf-8')
    prompt='Necesito una pieza de invitación a un laboratorio de escucha sobre los paisajes sonoros del campus. Está dirigido a la comunidad universitaria y busca explorar cómo los sonidos cotidianos transforman nuestra manera de percibir los espacios compartidos. La dependencia es Bienestar Universitario. No hay fecha, hora ni lugar confirmados. Propón un título atractivo y una redacción breve. Elige libremente la composición y los recursos tipográficos según la imagen; no todos los textos necesitan panel. Quiero una sola escena integrada, sin collage.'
    if custom_prompt is not None:
        prompt=custom_prompt.strip()
        if not prompt:raise ValueError('El prompt no puede estar vacío')
    (out/'prompt_usuario.txt').write_text(prompt,'utf-8')
    save(out/'seleccion.json',[dict(id='N001',topic='laboratorio de escucha y paisajes sonoros',prompt=prompt,data={},previous_response='',previous_metrics={})])
    files=[p for d in ('code','productor','recursos','native_compositor','typography_library') for p in (out/d).rglob('*') if p.is_file()]
    files += [out/n for n in ('runner.py','integrar_flujo_tipografico_v1.py','automatic_typography.py','typography_reference.py','seleccion.json','prompt_usuario.txt','visual_backend.json')]
    save(out/'protocolo.json',dict(production_modified=False,training=False,new_prompt=True,new_text=True,new_image=True,style_selected_by='Qwen _style_id within geometry generation',technical_checks_not_aesthetic_scores=True,files_sha256={str(p.relative_to(out)):sha(p) for p in files}))
    save(out/'estado.json',dict(status='prepared',total=1))
    (out/'README.md').write_text('# Flujo tipográfico integrado — copia aislada\n\nPrompt libre nuevo → interpretación Qwen → redacción RAG y controles actuales → dirección visual → PixArt adaptado → referencias geométricas y tipográficas → Qwen elige geometría y estilo en la misma generación → reparación medida, contraste y texto/paneles → PNG y SVG nativo editable. Se conserva el flujo original. No se reentrena ni instala paquetes.\n\nLa biblioteca tiene atributos observados y soporte desigual. Se ofrecen al modelo ocho planes con recursos implementados; no se afirma implementar los 55 atributos. Los planes son vocabulario de diseño, no plantillas temáticas. Se recupera evidencia visual; nunca se copian los hechos históricos. Cada propuesta puede seleccionar un plan diferente y cada rol puede ser libre o llevar panel. El contraste puede restaurar un panel y el ajuste puede reducir efectos, registrando esas decisiones.\n\nEsta integración no activa la interfaz anterior. Prompt y configuración están en esta carpeta; la prueba usa un evento sintético sin fecha/hora/lugar y una dependencia aportada explícitamente. No se transfieren métricas RAGAS previas. La revisión estética sigue siendo necesaria.\n','utf-8')
    (out/'ver_proceso.ps1').write_text("$env:PYTHONIOENCODING='utf-8'\n$env:PYTHONUTF8='1'\n$env:HF_HUB_OFFLINE='1'\n$env:TRANSFORMERS_OFFLINE='1'\n$Host.UI.RawUI.WindowTitle='UNAL - Flujo integrado: prompt a PNG y SVG'\n& '"+str(VPY)+"' -X utf8 -B -u '"+str(out/'runner.py')+"' run '"+str(out)+"' 2>&1 | Tee-Object -FilePath '"+str(out/'consola.log')+"' -Append\n",'utf-8-sig')
    print(out,flush=True)
    if start:
        import subprocess
        subprocess.Popen(['powershell.exe','-NoExit','-ExecutionPolicy','Bypass','-File',str(out/'ver_proceso.ps1')],creationflags=subprocess.CREATE_NEW_CONSOLE)

def interpret(out,folder):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    import transformers.tokenization_utils as legacy
    from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    if not hasattr(legacy,'PreTrainedTokenizerBase'):legacy.PreTrainedTokenizerBase=PreTrainedTokenizerBase
    from lmformatenforcer import JsonSchemaParser
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    case=next(c for c in read(out/'seleccion.json') if c['id']==folder.name);prompt=case['prompt']
    tok=AutoTokenizer.from_pretrained('@@QWEN_MODEL@@',local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained('@@QWEN_MODEL@@',local_files_only=True,device_map={'':0},torch_dtype=torch.float16,quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16,bnb_4bit_use_double_quant=True));model.eval()
    keys=['tema','objetivo','publico_objetivo','dependencia','fecha','hora','lugar']
    schema=dict(type='object',properties={k:dict(type='string') for k in keys},required=keys,additionalProperties=False)
    messages=[dict(role='system',content='Extract a structured brief in Spanish, JSON only. Summarize tema, objetivo and publico_objetivo. dependencia, fecha, hora and lugar must be exact substrings explicitly supplied as confirmed facts; otherwise return empty string. Explicitly unconfirmed data must be empty. Do not write public copy or invent facts.'),dict(role='user',content=prompt)]
    inputs=tok(tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False),return_tensors='pt').to(model.device)
    with torch.inference_mode():result=model.generate(**inputs,max_new_tokens=320,do_sample=False,prefix_allowed_tokens_fn=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(schema)),pad_token_id=tok.eos_token_id)
    raw=tok.decode(result[0,inputs.input_ids.shape[1]:],skip_special_tokens=True);(folder/'interpretacion_raw.txt').write_text(raw,'utf-8');data=json.loads(raw)
    for k in ('dependencia','fecha','hora','lugar'):
        if data[k] and data[k].casefold() not in prompt.casefold():raise ValueError('Dato no sustentado en el prompt: '+k)
    data.update(tipo_pieza='invitacion',formato='vertical',usar_datos_historicos=False,pedido_ordenado_v1=True,orientacion_editorial_v2=True,solicitud_original=prompt,editorial_instructions=[prompt,'Descripción breve; no publicar instrucciones de diseño ni datos pendientes.'])
    data['brief_editorial']=dict(schema_version='editorial-2',status='confirmed',pending=[],content_contract=dict(title_required=True,no_unconfirmed_claims=True,localized_revision=True,description_max_chars=260))
    save(folder/'entrada.json',data);save(folder/'interpretacion.json',dict(messages=messages,model='@@QWEN_MODEL@@',confirmed_substrings_checked=True))

def prepare(out,folder):
    target=folder/'layout';data=read(target/'pieza/input.json');blocks=data['blocks'];catalogue=read(out/'typography_library/catalogo_atributos.json')
    title=next(b['text'] for b in blocks if b['field']=='titulo');long=len(title)>75
    def plan(ident,features,surfaces,shape='rounded',subfeatures=None):
        return dict(id=ident,roles={b['field']:dict(features=(features if b['field']=='titulo' else subfeatures or [] if b['field']=='subtitulo' else []),surface=surfaces.get(b['field'],'auto'),shape=shape) for b in blocks})
    plans=[plan('sobrio',[],{}),plan('libre',[],{b['field']:'none' for b in blocks}),plan('mixto',['word'],dict(titulo='full',descripcion='none'),'organic'),plan('franjas',['scale'],dict(titulo='lines',descripcion='auto'),'ribbon'),plan('editorial',['italic'],dict(titulo='none',descripcion='full'),'rounded'),plan('rotulo',['shadow'],dict(titulo='full',descripcion='auto',cta='lines'),'pill'),plan('enfasis',(['scale'] if long else ['word','scale']),dict(titulo='auto',descripcion='none'),'rounded'),plan('sutil',['outline'],dict(titulo='auto',descripcion='auto'),'organic',subfeatures=['italic'])]
    combinations=[['word','italic'],['scale','shadow','tracking'],['glyph','outline'],['word','arc'],['italic','tracking','shadow'],['word','scale','stagger'],['outline','shadow','tilt'],['word','tracking'],['scale','outline','arc'],['glyph','italic','shadow'],['word','scale','italic','shadow'],['tracking','outline','stagger']]
    for i,features in enumerate(combinations):
        if long:features=[f for f in features if f not in ('glyph','tracking')]
        patterns=[dict(titulo='none',descripcion='auto',cta='full'),dict(titulo='full',descripcion='none',cta='auto'),dict(titulo='lines',descripcion='full',cta='none'),dict(titulo='auto',descripcion='auto',cta='lines')]
        plans.append(plan('variacion_'+str(i+1),features,patterns[i%4],['organic','rounded','ribbon','pill','torn','brush'][i%6],subfeatures=['italic'] if i%3==0 else []))
    # Compact visual evidence, independent of the current topic. No historical
    # wording is passed as public content.
    references=[];seen=set()
    wanted={'mixed_scale','word_color_emphasis','per_glyph_color','italic_visual','tracking_wide','arc_path','rotated_block','staggered_lines','offset_shadow','contrasting_outline','organic_panel','ribbon_panel','free_text_on_image'}
    for r in catalogue:
        hits=[o for o in r['visual_attributes'] if o['attribute'] in wanted]
        fresh={o['attribute'] for o in hits}-seen
        if fresh:
            references.append(dict(id=r['id'],image_sha256=r['image_sha256'],attributes=[dict(role=o['role'],attribute=o['attribute']) for o in hits[:4]]));seen.update(fresh)
        if wanted<=seen or len(references)>=10:break
    value=dict(plans=plans,references=references,title_chars=len(title),catalogue_sha256=sha(out/'typography_library/catalogo_atributos.json'),source='assistant visual annotations; not exact font/coordinate measurements',not_all_catalogue_attributes_implemented=True)
    save(target/'typography_plans.json',value)
    # A case without logistics has no paired-zones candidate. Previously its
    # second proposal fell back to the same left-flow search as the first.
    group_file=target/'code/space_groups_v2.py';group_code=group_file.read_text('utf-8')
    if "'centered_flow'" not in group_code:
        group_code=group_code.replace("for family in ('left_flow','paired_zones','adaptive_flow'):","for family in ('left_flow','paired_zones','centered_flow','adaptive_flow'):")
        group_code=group_code.replace("([40] if family=='left_flow' else [40,round((W-width)/2),W-width-40])","([40] if family=='left_flow' else [round((W-width)/2)] if family=='centered_flow' else [40,round((W-width)/2),W-width-40])")
        group_code=group_code.replace("['left_flow','paired_zones','adaptive_flow']","['left_flow','paired_zones' if 'informacion' in by else 'centered_flow','adaptive_flow']")
        compile(group_code,str(group_file),'exec');group_file.write_text(group_code,'utf-8')
    planner=target/'code/experiment.py';code=planner.read_text('utf-8')
    if 'AUTOMATIC_TYPOGRAPHY_SCHEMA' not in code:
        needle="        from compact_context import compact"
        addition="        # AUTOMATIC_TYPOGRAPHY_SCHEMA\n        typography=read(out/'typography_plans.json')\n        proposal['properties']['_style_id']=dict(type='string',enum=[p['id'] for p in typography['plans']])\n        proposal['required'].append('_style_id')\n"
        assert needle in code;code=code.replace(needle,addition+needle,1)
        needle="        save(folder/'messages.json',messages)"
        addition="        messages[0]['content']+=' Also select _style_id from typography_options in EACH proposal, based on actual copy lengths, calm regions and references. In each option a role array means [effects, surface, shape]. Vary styles when justified. Free text and line strips are valid for title and body; never force panels solely by role. Footer identity stays untouched. Do not reproduce all effects at once. The renderer checks contrast and measured fit.'\n        context=json.loads(messages[1]['content']);context['typography_options']=[dict(id=p['id'],roles={k:[v['features'],v['surface'],v['shape']] for k,v in p['roles'].items()}) for p in typography['plans']];context['typography_references']=typography['references']\n        messages[1]['content']=json.dumps(context,ensure_ascii=False)\n"
        assert needle in code;code=code.replace(needle,addition+needle,1)
        code=code.replace('>3000','>5200').replace('3000-token budget','5200-token budget').replace('max_new_tokens=2000','max_new_tokens=2300')
        marker="if __name__=='__main__':"
        hook="\n# AUTOMATIC_TYPOGRAPHY_RENDER\nfrom automatic_typography import install as install_typography, apply_source as typography_source\nimport editorial_surfaces_v3 as _surfaces\n_original_surface_source=_surfaces.adapt_source\ndef _combined_surface_source(code):return typography_source(_original_surface_source(code))\n_surfaces.adapt_source=_combined_surface_source\ninstall_typography(globals(),ROOT.parent/'typography_plans.json')\n\n"
        assert marker in code;code=code.replace(marker,hook+marker,1);compile(code,str(planner),'exec');planner.write_text(code,'utf-8')
    print('Biblioteca conectada:',len(plans),'planes,',len(references),'referencias; selección en la misma generación Qwen.',flush=True)

def recover(out,folder):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    import transformers.tokenization_utils as legacy
    from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    if not hasattr(legacy,'PreTrainedTokenizerBase'):legacy.PreTrainedTokenizerBase=PreTrainedTokenizerBase
    from lmformatenforcer import JsonSchemaParser
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    data=read(folder/'entrada.json');prior=read(folder/'texto/producto_disponible.json')
    if prior.get('contenido_generado'):raise ValueError('La recuperación solo se aplica cuando no existe borrador estructurado')
    recovered=read(folder/'texto/resultado_nativo.recuperacion.json')
    examples=[dict(id=r['id'],example=r.get('texto','')[:320]) for r in recovered.get('fuentes_recuperadas',[])[:2]]
    limits=dict(titulo=70,subtitulo=100,descripcion=250,cta=75)
    schema=dict(type='object',properties={k:dict(type='string',minLength=0 if k=='subtitulo' else 5,maxLength=v) for k,v in limits.items()},required=list(limits),additionalProperties=False)
    brief={k:data.get(k,'') for k in ('tema','objetivo','publico_objetivo','dependencia','fecha','hora','lugar')}
    messages=[dict(role='system',content='Redacta un borrador universitario breve en español y devuelve solo el JSON. Escribe un título atractivo, un subtítulo opcional, una descripción de una o dos frases y una llamada breve. Cada campo aporta algo distinto. Los ejemplos RAG ilustran el tono, nunca aportan hechos al nuevo evento. No inventes fechas, horarios, lugares, beneficios, inscripción ni enlaces. No publiques datos pendientes o instrucciones de diseño. Evita repetir oraciones. Respeta estrictamente los límites de caracteres del esquema.'),dict(role='user',content=json.dumps(dict(brief=brief,style_examples=examples,character_limits=limits),ensure_ascii=False))]
    save(folder/'texto/recuperacion_acotada_messages.json',messages)
    tok=AutoTokenizer.from_pretrained('@@QWEN_MODEL@@',local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained('@@QWEN_MODEL@@',local_files_only=True,device_map={'':0},torch_dtype=torch.float16,quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16,bnb_4bit_use_double_quant=True));model.eval()
    inputs=tok(tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False),return_tensors='pt').to(model.device)
    rawfile=folder/'texto/recuperacion_acotada_raw.txt'
    if rawfile.exists():raw=rawfile.read_text('utf-8')
    else:
        callback=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(schema))
        with torch.inference_mode():y=model.generate(**inputs,max_new_tokens=480,do_sample=False,repetition_penalty=1.08,prefix_allowed_tokens_fn=callback,pad_token_id=tok.eos_token_id)
        raw=tok.decode(y[0,inputs.input_ids.shape[1]:],skip_special_tokens=True);rawfile.write_text(raw,'utf-8')
    try:draft=json.loads(raw)
    except json.JSONDecodeError:
        # Recover only fully completed JSON strings. Never invent content to
        # close a broken field or declare the original response successful.
        import re
        draft={};decoder=json.JSONDecoder()
        for key in limits:
            match=re.search(r'"'+key+r'"\s*:\s*',raw)
            if match:
                try:value,_=decoder.raw_decode(raw[match.end():])
                except json.JSONDecodeError:continue
                if isinstance(value,str):draft[key]=value
        missing=set(limits)-set(draft)
        if missing!={'cta'}:raise ValueError('Incomplete bounded draft; completed strings preserved without replacement')
        cta_messages=[dict(role='system',content='Escribe solo una llamada a la acción breve, natural y coherente con el borrador: una frase de 5 a 12 palabras, máximo 75 caracteres. Sin explicaciones, comillas, fechas, lugares, enlaces ni instrucciones de diseño. No repitas el título.'),dict(role='user',content=json.dumps(draft,ensure_ascii=False))]
        tx=tok(tok.apply_chat_template(cta_messages,tokenize=False,add_generation_prompt=True,enable_thinking=False),return_tensors='pt').to(model.device)
        with torch.inference_mode():answer=model.generate(**tx,max_new_tokens=96,do_sample=False,repetition_penalty=1.08,pad_token_id=tok.eos_token_id)
        cta_raw=tok.decode(answer[0,tx.input_ids.shape[1]:],skip_special_tokens=True);(folder/'texto/recuperacion_cta_raw.txt').write_text(cta_raw,'utf-8');save(folder/'texto/recuperacion_cta_messages.json',cta_messages)
        cta=next((line.strip().strip('"') for line in cta_raw.splitlines() if line.strip()),'')
        if not 5<=len(cta)<=75:raise ValueError('CTA recovery outside the bounded contract; raw response retained')
        draft['cta']=cta
    for k,limit in limits.items():assert len(draft[k])<=limit,'Longitud excedida'
    product=dict(contenido_generado=draft,status='borrador_con_observaciones',execution_status='recovered',observaciones=['Recuperación acotada después de tres salidas no estructuradas. Revisión editorial pendiente; no se declara aprobación.'],provenance=dict(model='Qwen/Qwen3-4B base',writer_adapter_used=False,rag_references=[r['id'] for r in examples],original_artifacts_preserved=True,not_manually_written=True))
    save(folder/'texto/producto_recuperado_acotado.json',product);print('Borrador de recuperación generado:',json.dumps(draft,ensure_ascii=False),flush=True)

def publish(out,folder):
    from xml.etree import ElementTree as ET
    from PIL import Image
    import base64
    root=folder/'layout';data=read(root/'pieza/input.json');results=read(root/'results.json')[0];best=results['selected'];dest=folder/'entrega';dest.mkdir(exist_ok=True)
    if not best:raise ValueError('No composed candidate; preserve earlier drafts')
    cards=[];checks=[]
    for i in range(1,4):
        path=root/f'pieza/candidate_{i:02}';record=read(path/'result.json')
        if not record.get('preview'):continue
        piece=root/'pieza'/record['preview'];svg=piece.parent/'composicion.svg';tree=ET.parse(svg)
        texts={el.attrib['data-field']:el.attrib['data-original-text'] for el in tree.iter() if 'data-original-text' in el.attrib and 'data-field' in el.attrib}
        assert texts=={b['field']:b['text'] for b in data['blocks']},'Public copy changed'
        png=dest/f'candidato_{i:02}.png';vector=dest/f'candidato_{i:02}_editable.svg';shutil.copy2(piece,png);shutil.copy2(svg,vector)
        with Image.open(png) as image:W,H=image.size
        wrapper=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><image width="{W}" height="{H}" href="data:image/png;base64,'+base64.b64encode(png.read_bytes()).decode()+'"/></svg>'
        (dest/f'candidato_{i:02}_exacto.svg').write_text(wrapper,'utf-8')
        layout=read(piece.parent/'layout.json');decisions=layout.get('automatic_typography',{})
        save(dest/f'candidato_{i:02}_decisiones.json',decisions)
        checks.append(dict(candidate=i,text_preserved=True,style=decisions.get('plan_id'),block_decisions=decisions.get('decisions',[]),png_sha256=sha(png),editable_svg=True))
        style_details='<p>'+html.escape('; '.join(d['field']+': '+', '.join(d['features'])+' / '+d['effective_surface']+' / '+d['shape'] for d in decisions.get('decisions',[])))+'</p>'
        cards.append(f'<article><h2>Propuesta {i} · {html.escape(str(decisions.get("plan_id")))}</h2><img src="{png.name}">{style_details}<p><a download href="{png.name}">PNG</a> · <a download href="{vector.name}">SVG editable</a> · <a download href="candidato_{i:02}_exacto.svg">SVG exacto</a></p><a href="candidato_{i:02}_decisiones.json">Decisiones y ajustes</a></article>')
    with zipfile.ZipFile(dest/'archivos_descargables.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in dest.iterdir():
            if p.suffix in ('.png','.svg','.json'):z.write(p,p.name)
        license_file=Path('@@FONTS@@/OFL.txt')
        if license_file.exists():z.write(license_file,'Ancizar_Sans_OFL.txt')
    (dest/'revision.html').write_text('<!doctype html><meta charset="utf-8"><title>Flujo integrado · propuestas</title><style>body{font:17px/1.5 system-ui;margin:30px;background:#edf2f1;color:#183e42}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:24px}article{padding:22px;background:white;border-radius:12px}img{width:100%}</style><h1>Nuevo prompt → redacción → PixArt → composición y SVG</h1><p>Atributos, paneles, formas y tintas elegidos por Qwen para cada bloque; el contraste puede restaurar paneles y el ajuste puede reducir efectos. Revisión visual pendiente. Fondo e identidad raster; textos y paneles editables. Los efectos y fuentes pueden variar entre editores.</p><a download href="archivos_descargables.zip">Descargar archivos</a><main>'+''.join(cards)+'</main>','utf-8')
    save(dest/'verificacion.json',dict(candidates=checks,distinct_visual_results=len({r['png_sha256'] for r in checks}),source_image_sha256=sha(root/'pieza/source.png'),production_modified=False,model_typography_by_block=[{k:v['typography'] for k,v in p.items() if isinstance(v,dict) and 'typography' in v} for p in read(root/'pieza/proposals.json')['proposals']],style_selection='model_per_block',quality='pending_visual_review'))
    print('Entrega completa PNG + SVG:',dest/'revision.html',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['setup','interpret','prepare','publish','recover']);p.add_argument('out',type=Path,nargs='?');p.add_argument('folder',type=Path,nargs='?');p.add_argument('--prompt');p.add_argument('--prompt-file',type=Path);p.add_argument('--start',action='store_true');a=p.parse_args()
    if a.prompt is not None and a.prompt_file is not None:p.error('Usa --prompt o --prompt-file, no ambos')
    if a.mode=='setup':setup(a.prompt_file.read_text('utf-8-sig') if a.prompt_file else a.prompt,a.start)
    elif a.mode=='interpret':interpret(a.out,a.folder)
    elif a.mode=='prepare':prepare(a.out,a.folder)
    elif a.mode=='recover':recover(a.out,a.folder)
    else:publish(a.out,a.folder)
