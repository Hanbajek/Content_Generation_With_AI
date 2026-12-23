"""Interface bridge to the frozen automatic PixArt pipeline. No model imports here."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
from datetime import datetime
import storage

ROOT = Path(__file__).resolve().parent
SOURCE = Path('@@FLOW@@')
VPY = Path('@@VISUAL_PYTHON@@')

def read(p): return json.loads(Path(p).read_text('utf-8-sig'))
def save(p, value):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    temporary = p.with_suffix(p.suffix+'.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), 'utf-8')
    temporary.replace(p)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def apply_guided(data, brief):
    # Recompile archived form on the current live bridge; frozen runs keep their
    # own source. This also separates channels for previously saved UI drafts.
    from brief import compile_brief
    brief=compile_brief(brief['form'])
    data.update(brief['structured_fields'])
    data['editorial_instructions'] = list(brief['editorial_instructions'])
    data['solicitud_original'] = brief['text_request']
    data['instrucciones_visuales'] = list(brief['visual_instructions'])
    data['pedido_literal_usuario'] = brief['form']['prompt']
    data['preferencias_textuales'] = {k:brief['form'][k] for k in ('subtitle','body','cta','slogan','length')}
    data['brief_confirmado'] = True
    return data

def safe_fact(value, prompt):
    """Retain only literal evidence; an explanatory conversion isn't a new fact."""
    if not value or value.casefold() in prompt.casefold(): return value
    literal = value.split(' (', 1)[0].strip()
    return literal if literal and literal.casefold() in prompt.casefold() else ''

def output_preferences(product, brief, folder):
    """Omit explicitly unwanted fields, preserving the original model draft."""
    import copy
    result=copy.deepcopy(product)
    content=result.get('contenido_generado')
    if not content:return result
    save(folder/'texto/producto_antes_preferencias_interfaz.json',product)
    changes=[]
    for control,field in (('subtitle','subtitulo'),('body','descripcion'),('cta','cta'),('slogan','lema')):
        if brief['form'][control]=='omit' and content.get(field):
            changes.append(field);content[field]=None
    if brief['form']['fixed_title']:
        content['titulo']=brief['form']['fixed_title'];changes.append('titulo_confirmado')
    save(folder/'preferencias_interfaz_aplicadas.json',dict(changed_fields=changes,original_draft_preserved=True))
    return result

def prepare(job):
    from brief import compile_brief
    brief = compile_brief(read(job/'brief.json')['form'])
    builder = load('guided_flow_builder', SOURCE/'integrar_flujo_tipografico_v1.py')
    config = load('guided_flow_config', SOURCE/'configurar_atributos_por_bloque.py')
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer): builder.setup(brief['request_text'], False)
    out = Path(buffer.getvalue().strip().splitlines()[-1])
    with contextlib.redirect_stdout(buffer): config.configure(out, False)
    save(out/'guided_brief.json', brief)
    bridge = out/'guided_interface_bridge.py'
    shutil.copy2(__file__, bridge)
    code = (out/'integrar_flujo_tipografico_v1.py').read_text('utf-8')
    # The UI's automatic intent must be inferred, not forced to invitation.
    needle="keys=['tema','objetivo','publico_objetivo','dependencia','fecha','hora','lugar']"
    assert needle in code
    code=code.replace(needle,"keys=['tema','objetivo','publico_objetivo','dependencia','fecha','hora','lugar','tipo_pieza']",1)
    needle="    messages=[dict(role='system',content='Extract a structured brief"
    assert needle in code
    code=code.replace(needle,"    schema['properties']['tipo_pieza']['enum']=['invitacion','convocatoria','aviso','conmemoracion','informativa']\n"+needle,1)
    code=code.replace('Summarize tema, objetivo and publico_objetivo.', 'Summarize tema, objetivo and publico_objetivo. Classify tipo_pieza by communicative intent using its allowed values; do not always choose invitacion.',1)
    code=code.replace("data.update(tipo_pieza='invitacion',formato='vertical'", "data.update(formato='vertical'",1)
    old = "        if data[k] and data[k].casefold() not in prompt.casefold():raise ValueError('Dato no sustentado en el prompt: '+k)"
    assert old in code
    code = code.replace(old, "        from guided_interface_bridge import safe_fact\n        original=data[k];data[k]=safe_fact(original,prompt)\n        if original!=data[k]:save(folder/('observacion_interpretacion_'+k+'.json'),dict(original=original,retained=data[k],reason='literal evidence only'))", 1)
    old = "    save(folder/'entrada.json',data);save(folder/'interpretacion.json'"
    assert old in code
    code = code.replace(old, "    from guided_interface_bridge import apply_guided\n    data=apply_guided(data,read(out/'guided_brief.json'))\n"+old, 1)
    compile(code, str(out/'integrar_flujo_tipografico_v1.py'), 'exec')
    (out/'integrar_flujo_tipografico_v1.py').write_text(code, 'utf-8')
    runner=out/'runner.py';code=runner.read_text('utf-8')
    needle="                save(folder/'texto.json',product)"
    assert needle in code
    code=code.replace(needle,"                from guided_interface_bridge import output_preferences\n                product=output_preferences(product,read(out/'guided_brief.json'),folder)\n"+needle,1)
    code=code.replace('Use a coherent editorial illustration with adult university participants', 'Honor any explicit estilo_visual and concepto_visual in the request; otherwise use a coherent editorial illustration with adult university participants')
    compile(code,str(runner),'exec');runner.write_text(code,'utf-8')
    selected = read(out/'seleccion.json')
    selected[0]['topic'] = brief['form']['prompt'][:100]
    selected[0]['prompt'] = brief['model_request']
    save(out/'seleccion.json', selected)
    # The copied bridge imports storage but never writes from model stages.
    shutil.copy2(ROOT/'storage.py', out/'storage.py')
    # Needed by apply_guided when invoked from a separately frozen model stage.
    for name in ('brief.py','visual_policy.py'):
        shutil.copy2(ROOT/name,out/name)
    protocol = read(out/'protocolo.json')
    protocol.update(interface_job=str(job), interface_flow='automatic_per_block_v2', guided_fields_override=True)
    for name in ('runner.py','integrar_flujo_tipografico_v1.py','seleccion.json','guided_brief.json','guided_interface_bridge.py','storage.py','brief.py','visual_policy.py'):
        protocol['files_sha256'][name] = hashlib.sha256((out/name).read_bytes()).hexdigest()
    save(out/'protocolo.json', protocol)
    save(job/'flujo.json', dict(version='automatic_per_block_v2', run=str(out), source=str(SOURCE), requested_variants=brief['form']['quantity']))
    return out

def collect(job, out, quantity):
    """Publish local HTTP-safe copies, while retaining the full frozen external run."""
    source = out/'N001/entrega'
    destination = job/'propuestas'
    if source.exists(): shutil.copytree(source, destination, dirs_exist_ok=True)
    text = out/'N001/texto.json'
    if text.exists(): shutil.copy2(text, job/'resultado_textual.json')
    for name in ('estado.json','protocolo.json','configuracion_atributos.json'):
        if (out/name).exists(): shutil.copy2(out/name, job/name)
    rows = []
    for index in range(1, quantity+1):
        row = dict(number=index, status='needs_review', stage='Resultado conservado para revisión', artifacts=[])
        for suffix, label in (('.png','Descargar PNG'),('_editable.svg','Descargar SVG editable'),('_exacto.svg','Descargar SVG de aspecto exacto')):
            name = f'candidato_{index:02d}'+suffix
            if (destination/name).exists():
                relative = 'propuestas/'+name
                row['artifacts'].append(dict(name=name,path=relative,label=label,download=True))
                if suffix=='.png': row['preview']=relative
        for name in ('revision.html','archivos_descargables.zip'):
            if (destination/name).exists():row['artifacts'].append(dict(name=name,path='propuestas/'+name))
        if text.exists(): row['artifacts'].append(dict(name='resultado_textual.json',path='resultado_textual.json'))
        if row.get('preview'): row.update(status='completed_draft',stage='Borrador disponible · revisión editorial y visual pendiente')
        else:
            state = read(out/'N001/status.json') if (out/'N001/status.json').exists() else read(out/'estado.json')
            row['error'] = state.get('error','No se produjo una composición completa. Se conservaron los registros y el texto disponible.')
        rows.append(row)
    return rows

def run(job):
    brief = read(job/'brief.json')
    summary = dict(status='running', items=[dict(number=1,status='running',stage='Preparando flujo PixArt automático',artifacts=[])],quantity=brief['form']['quantity'],flow='automatic_per_block_v2',started_at=datetime.now().astimezone().isoformat())
    def update(capture=False):
        save(job/'status.json',summary)
        storage.sync_job(job,summary,capture=capture)
    update()
    try:
        out=prepare(job)
        print('Flujo automático por bloque. Ejecución:',out,flush=True)
        env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        with (job/'worker.log').open('a',encoding='utf-8') as log:
            child=subprocess.Popen([str(VPY),'-X','utf8','-B','-u',str(out/'runner.py'),'run',str(out)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',env=env)
            save(job/'model_process.json',dict(pid=child.pid,run=str(out)))
            for line in child.stdout:
                print(line,end='',flush=True);log.write(line);log.flush()
                if line.strip().startswith('ETAPA:') or 'GPU ocupada' in line:
                    summary['items'][0]['stage']=line.strip();update()
            code=child.wait()
        summary['items']=collect(job,out,brief['form']['quantity'])
        summary['exit_code']=code
        summary['status']='completed' if all(x['status']=='completed_draft' for x in summary['items']) else 'completed_with_observations'
    except Exception as exc:
        traceback.print_exc()
        summary.update(status='completed_with_observations',error=str(exc))
        summary['items'][0].update(status='needs_review',stage='Consultar registros y resultados conservados')
    summary['finished_at']=datetime.now().astimezone().isoformat();update(True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--job',type=Path,required=True);args=parser.parse_args();run(args.job)
