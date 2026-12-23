"""Supervisor textual con producto persistente y recuperacion de interrupciones."""
import argparse,html,json,os,queue,subprocess,threading,time
from pathlib import Path
from producto import Store,atomic
R=Path(__file__).resolve().parent;BASE=Path(r'@@TEMPLATE@@\recursos')
PY=Path('@@TEXT_PYTHON@@')
def render(folder,product):
    fields=''.join('<p><b>'+html.escape(k)+':</b> '+html.escape(str(v))+'</p>' for k,v in product.get('contenido_generado',{}).items() if v)
    notes=''.join('<li>'+html.escape(str(v))+'</li>' for v in product.get('observaciones',[])+product.get('technical_observations',[]))
    if not fields:fields='<p>Solicitud conservada. El modelo no llego a producir un texto recuperable.</p>'
    (folder/'revision.html').write_text('<meta charset="utf-8"><title>Producto textual disponible</title><style>body{font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:25px;color:#193c45;background:#f4f7f6}main{padding:28px;background:white;border-radius:12px}</style><main><h1>'+html.escape(product['status'].replace('_',' '))+'</h1><p>Estado tecnico: '+html.escape(product['execution_status'])+'</p>'+fields+'<h2>Observaciones para el editor</h2><ul>'+notes+'</ul><p>La ausencia de observaciones no equivale a aprobacion institucional. Versiones y registros conservados.</p></main>',encoding='utf-8')
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True,type=Path);parser.add_argument('--output-dir',required=True,type=Path);parser.add_argument('--timeout',type=int,default=900);args=parser.parse_args()
    folder=args.output_dir.resolve();folder.mkdir(parents=True,exist_ok=True)
    if (folder/'ejecucion.json').exists():raise RuntimeError('Ejecucion existente conservada: usa otra carpeta para una prueba nueva.')
    data=json.loads(args.input.read_text('utf-8-sig'));atomic(folder/'entrada.json',data)
    store=Store(folder,data);render(folder,store.publish())
    command=[str(PY),'-u',str(R/'ejecutar_resiliente.py'),str(R/'runtime_medido.py'),str(R/'codigo/modulo_rag_qwen/03_rag_qwen_lora.py'),
        '--config',str(folder/'entrada.json'),'--output',str(folder/'resultado_nativo.json'),'--adapter',str(BASE/'adaptador'),
        '--index-dir',str(BASE/'indice'),'--rules',str(BASE/'indice/reglas_oficiales.json'),'--top-k','5','--max-new-tokens','800','--max-candidates','3','--no-memory']
    atomic(folder/'configuracion.json',dict(command=command,timeout=args.timeout,production_modified=False,
        selection='Heuristica de integridad y observaciones; no certificacion semantica.',code_version='borrador_disponible_v3'))
    env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1',PYTHONUNBUFFERED='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
    print('>>>',subprocess.list2cmdline(command),flush=True);start=time.monotonic();events=queue.Queue();timeout=False
    with (folder/'generacion.log').open('w',encoding='utf-8') as log:
        process=subprocess.Popen(command,cwd=R/'codigo',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
        def pump():
            for line in process.stdout:events.put(line)
            events.put(None)
        threading.Thread(target=pump,daemon=True).start();last_version=-1;last_progress=start
        while True:
            current=json.loads((folder/'producto_disponible.json').read_text('utf-8'))
            if current['versions']!=last_version:
                render(folder,current);last_version=current['versions'];print('Producto:',current['status'],'versiones:',last_version,flush=True)
            if time.monotonic()-start>args.timeout:
                timeout=True;process.kill();process.wait();break
            try:
                line=events.get(timeout=1)
                if line is None:break
                print(line,end='',flush=True);log.write(line);log.flush()
            except queue.Empty:pass
            if time.monotonic()-last_progress>30:
                print('Proceso activo:',round(time.monotonic()-start),'s. Producto recuperable conservado.',flush=True);last_progress=time.monotonic()
        code=process.wait()
    recovered=Store(folder,data)
    product=recovered.finish('completed' if code==0 else 'technical_error',
        'Tiempo agotado; se recupera el borrador guardado.' if timeout else f'Proceso nativo termino con codigo {code}; se conserva el producto.' if code else None)
    render(folder,product)
    atomic(folder/'ejecucion.json',dict(native_exit_code=code,timeout=timeout,seconds=time.monotonic()-start,
        product_status=product['status'],model_draft_available=bool(product['contenido_generado']),technical_status=product['execution_status']))
    print('Producto conservado:',folder/'revision.html',flush=True)
if __name__=='__main__':main()
