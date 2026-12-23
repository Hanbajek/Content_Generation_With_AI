"""Interfaz local sin dependencias nuevas. Cola única para no competir por GPU."""
import argparse,json,mimetypes,os,secrets,subprocess,sys,threading,webbrowser
from datetime import datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urlsplit
from brief import compile_brief,BriefError
import storage

ROOT=Path(__file__).resolve().parent
JOBS=ROOT/'ejecuciones'
TEXT_PY=Path('@@TEXT_PYTHON@@')
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.Lock()
ACTIVE=None

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')

def read(path):
    return json.loads(path.read_text('utf-8'))

def readiness():
    flow=Path('@@FLOW@@')
    required=[TEXT_PY,Path('@@VISUAL_PYTHON@@'),ROOT/'worker_tipografia_automatica.py',flow/'configurar_atributos_por_bloque.py',flow/'integrar_flujo_tipografico_v1.py',flow/'automatic_typography.py']
    missing=[str(p) for p in required if not p.is_file()]
    return dict(ready=not missing,missing=missing)

def status(job):
    try:data=read(job/'status.json')
    except (FileNotFoundError,json.JSONDecodeError):data=dict(status='starting',items=[])
    data['id']=job.name
    try:data['prompt']=read(job/'brief.json')['form']['prompt']
    except (FileNotFoundError,KeyError,json.JSONDecodeError):data['prompt']=''
    return data

def launch(brief):
    global ACTIVE
    with LOCK:
        if ACTIVE is not None and ACTIVE.poll() is None:raise RuntimeError('Ya hay una generación en curso. Puedes seguir preparando otra solicitud mientras termina.')
        # Tras reiniciar, no duplicar silenciosamente un trabajo que pudo continuar.
        for old in JOBS.glob('*/status.json'):
            if read(old).get('status') in ('running','starting'):
                raise RuntimeError('Hay una ejecución anterior pendiente de comprobar. Revisa el historial antes de iniciar otra.')
        if not readiness()['ready']:raise RuntimeError('No se encuentran todos los componentes del flujo local. Revisa la configuración del servidor.')
        job=JOBS/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3));job.mkdir(parents=True)
        write(job/'brief.json',brief);initial=dict(status='starting',items=[],quantity=brief['form']['quantity'])
        write(job/'status.json',initial);storage.sync_job(job,initial,capture=True)
        env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
        command=[str(TEXT_PY),'-u',str(ROOT/'worker_tipografia_automatica.py'),'--job',str(job)]
        try:
            if os.name=='nt':
                console=job/'ver_proceso.ps1'
                def quoted(v):return "'"+str(v).replace("'","''")+"'"
                console.write_text("$env:PYTHONIOENCODING='utf-8'\n$env:PYTHONUTF8='1'\n$Host.UI.RawUI.WindowTitle='UNAL - Generación con atributos automáticos'\n& "+' '.join(quoted(v) for v in command)+" 2>&1 | Tee-Object -FilePath "+quoted(job/'consola.log')+" -Append\n",'utf-8-sig')
                ACTIVE=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(console)],env=env,cwd=ROOT,creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                with (job/'worker.log').open('w',encoding='utf-8') as log:
                    ACTIVE=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=env,cwd=ROOT)
            write(job/'process.json',dict(pid=ACTIVE.pid,command=command))
        except Exception:
            failure=dict(status='failed',items=[],error='No se pudo iniciar el proceso.')
            write(job/'status.json',failure);storage.sync_job(job,failure,capture=True);raise
        process=ACTIVE
        def monitor():
            code=process.wait();current=status(job)
            if current['status'] in ('running','starting'):
                current.update(status='failed',error='El proceso terminó antes de completar el lote. Los registros se conservaron.',exit_code=code)
                write(job/'status.json',current)
            storage.sync_job(job,current,capture=True)
        threading.Thread(target=monitor,daemon=True).start()
        return status(job)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):pass
    def json(self,data,code=200):
        payload=json.dumps(data,ensure_ascii=False).encode('utf-8');self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
    def file(self,path):
        if not path.is_file():return self.json(dict(error='Archivo no encontrado.'),404)
        content=path.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(path)[0] or 'application/octet-stream')
        self.send_header('Cache-Control','no-store')
        if path.suffix.lower() in ('.png','.svg','.zip') and urlsplit(self.path).query=='download=1':
            self.send_header('Content-Disposition','attachment; filename="'+path.name+'"')
        self.send_header('Content-Length',str(len(content)));self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(content)
    def valid_host(self):
        return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
    def do_GET(self):
        if not self.valid_host():return self.json(dict(error='Acceso local requerido.'),403)
        route=unquote(urlsplit(self.path).path)
        if route=='/api/session':return self.json(dict(token=TOKEN,**readiness()))
        if route=='/api/archive':return self.json(storage.summary())
        if route=='/api/database':
            content=storage.export_backup();self.send_response(200)
            self.send_header('Content-Type','application/vnd.sqlite3');self.send_header('Content-Disposition','attachment; filename="archivo_creativo.sqlite3"')
            self.send_header('Content-Length',str(len(content)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
        if route=='/api/jobs':return self.json([status(p) for p in sorted(JOBS.glob('*'),reverse=True) if p.is_dir() and (p/'brief.json').is_file() and (p/'status.json').is_file()][:50])
        if route.startswith('/api/jobs/'):
            name=route.removeprefix('/api/jobs/')
            if not name or '/' in name or '\\' in name or '..' in name:return self.json(dict(error='Identificador inválido.'),400)
            folder=JOBS/name
            if not folder.is_dir():return self.json(dict(error='Ejecución no encontrada.'),404)
            return self.json(status(folder))
        if route.startswith('/files/'):
            base=JOBS.resolve();candidate=(base/route.removeprefix('/files/')).resolve()
            if not candidate.is_relative_to(base):return self.json(dict(error='Ruta no permitida.'),403)
            if candidate.suffix.lower() not in ('.html','.png','.svg','.json','.log','.txt','.md','.jpg','.jpeg','.zip'):return self.json(dict(error='Tipo no permitido.'),403)
            return self.file(candidate)
        if route=='/':return self.file(ROOT/'static/index.html')
        if route in ('/app.js','/style.css'):return self.file(ROOT/'static'/route[1:])
        return self.json(dict(error='No encontrado.'),404)
    def do_POST(self):
        origin=self.headers.get('Origin')
        if not self.valid_host() or self.headers.get('X-Local-Token')!=TOKEN or origin not in (None,f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):
            return self.json(dict(error='Abre la interfaz desde su dirección local.'),403)
        route=urlsplit(self.path).path
        if self.headers.get_content_type()!='application/json':return self.json(dict(error='Se requiere JSON.'),415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=80000:raise ValueError('Tamaño de solicitud no admitido.')
            raw=json.loads(self.rfile.read(length));brief=compile_brief(raw)
            if route=='/api/preview':return self.json(brief)
            if route=='/api/save':
                job=JOBS/('solicitud_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3))
                job.mkdir(parents=True);saved=dict(status='saved',items=[],quantity=brief['form']['quantity'])
                write(job/'brief.json',brief);write(job/'status.json',saved);storage.sync_job(job,saved,capture=True)
                return self.json(dict(id=job.name,status='saved'),201)
            if route=='/api/generate':return self.json(launch(brief),202)
            return self.json(dict(error='Ruta desconocida.'),404)
        except BriefError as exc:return self.json(dict(error='Revisa los campos indicados.',fields=exc.errors),422)
        except (ValueError,UnicodeDecodeError) as exc:return self.json(dict(error=str(exc)),400)
        except RuntimeError as exc:return self.json(dict(error=str(exc)),409)
        except Exception:return self.json(dict(error='No se pudo iniciar la solicitud. Los registros permanecen disponibles.'),500)

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--open',action='store_true');a=p.parse_args()
    JOBS.mkdir(parents=True,exist_ok=True)
    storage.import_existing(JOBS)
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler);address=f'http://127.0.0.1:{server.server_port}'
    print('Interfaz local: '+address,flush=True)
    if a.open:webbrowser.open(address)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=='__main__':main()
