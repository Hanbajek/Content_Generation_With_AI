"""Archivo SQLite local: solicitudes, piezas, archivos íntegros e historial."""
import hashlib,json,mimetypes,sqlite3,tempfile
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATABASE=ROOT/'datos/archivo_creativo.sqlite3'

def now():return datetime.now(timezone.utc).isoformat()
def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True)

@contextmanager
def connect(database=None):
    path=Path(database or DATABASE);path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=30)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback();raise
    finally:db.close()

def initialize(database=None):
    with connect(database) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS requests (
          id TEXT PRIMARY KEY, prompt TEXT NOT NULL, organized_request TEXT NOT NULL,
          brief_json TEXT NOT NULL, state TEXT NOT NULL, status_json TEXT NOT NULL,
          folder TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pieces (
          request_id TEXT NOT NULL REFERENCES requests(id), number INTEGER NOT NULL,
          state TEXT NOT NULL, stage TEXT, generated_text_json TEXT, preview_path TEXT,
          details_json TEXT NOT NULL, updated_at TEXT NOT NULL,
          PRIMARY KEY(request_id,number));
        CREATE TABLE IF NOT EXISTS artifacts (
          id INTEGER PRIMARY KEY, request_id TEXT NOT NULL REFERENCES requests(id),
          piece_number INTEGER, relative_path TEXT NOT NULL, sha256 TEXT NOT NULL,
          mime_type TEXT NOT NULL, size_bytes INTEGER NOT NULL, content BLOB NOT NULL,
          created_at TEXT NOT NULL, UNIQUE(request_id,relative_path,sha256));
        CREATE INDEX IF NOT EXISTS artifact_request ON artifacts(request_id,piece_number);
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY, request_id TEXT NOT NULL REFERENCES requests(id),
          state TEXT NOT NULL, snapshot_json TEXT NOT NULL, created_at TEXT NOT NULL);
        PRAGMA user_version=1;
        ''')

def sync_job(folder,state=None,capture=False,database=None):
    """Idempotente por contenido. Conserva versiones y no depende de las rutas."""
    folder=Path(folder);briefpath=folder/'brief.json'
    if not briefpath.is_file():return
    brief=json.loads(briefpath.read_text('utf-8'))
    if state is None:state=json.loads((folder/'status.json').read_text('utf-8'))
    initialize(database);stamp=now();snapshot=encode(state)
    with connect(database) as db:
        db.execute('''INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?)
          ON CONFLICT(id) DO UPDATE SET prompt=excluded.prompt,organized_request=excluded.organized_request,
          brief_json=excluded.brief_json,state=excluded.state,status_json=excluded.status_json,
          folder=excluded.folder,updated_at=excluded.updated_at''',
          (folder.name,brief['form']['prompt'],brief['request_text'],encode(brief),state['status'],snapshot,str(folder.resolve()),stamp,stamp))
        for item in state.get('items',[]):
            number=item['number'];copy=None
            paths=[a['path'] for a in item.get('artifacts',[]) if a['name']=='resultado_textual.json']
            # Preferir el resultado textual final del borrador visual, si existe.
            for relative in paths:
                path=(folder/relative).resolve()
                if path.is_relative_to(folder.resolve()) and path.is_file():
                    value=json.loads(path.read_text('utf-8'))
                    copy=encode(value.get('contenido_generado',value))
            db.execute('''INSERT INTO pieces VALUES(?,?,?,?,?,?,?,?)
              ON CONFLICT(request_id,number) DO UPDATE SET state=excluded.state,stage=excluded.stage,
              generated_text_json=COALESCE(excluded.generated_text_json,pieces.generated_text_json),
              preview_path=excluded.preview_path,details_json=excluded.details_json,updated_at=excluded.updated_at''',
              (folder.name,number,item['status'],item.get('stage'),copy,item.get('preview'),encode(item),stamp))
        last=db.execute('SELECT snapshot_json FROM events WHERE request_id=? ORDER BY id DESC LIMIT 1',(folder.name,)).fetchone()
        if last is None or last[0]!=snapshot:
            db.execute('INSERT INTO events(request_id,state,snapshot_json,created_at) VALUES(?,?,?,?)',(folder.name,state['status'],snapshot,stamp))
    if capture:capture_files(folder,database)

def capture_files(folder,database=None):
    folder=Path(folder).resolve()
    # Capturar al terminar cada pieza, no volver a copiar imágenes en cada latido.
    for path in sorted(folder.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in ('.png','.jpg','.jpeg','.svg','.json','.html','.log','.txt','.md'):continue
        resolved=path.resolve()
        if not resolved.is_relative_to(folder):continue
        relative=path.relative_to(folder).as_posix();data=path.read_bytes();digest=hashlib.sha256(data).hexdigest()
        first=relative.split('/')[0];piece=int(first[6:]) if first.startswith('pieza_') and first[6:].isdigit() else None
        with connect(database) as db:
            db.execute('''INSERT OR IGNORE INTO artifacts(request_id,piece_number,relative_path,sha256,mime_type,size_bytes,content,created_at)
                VALUES(?,?,?,?,?,?,?,?)''',
                (folder.name,piece,relative,digest,mimetypes.guess_type(path)[0] or 'application/octet-stream',len(data),sqlite3.Binary(data),now()))

def import_existing(jobs,database=None):
    initialize(database);count=0
    for folder in sorted(Path(jobs).glob('*')):
        if folder.is_dir() and (folder/'brief.json').is_file() and (folder/'status.json').is_file():
            state=json.loads((folder/'status.json').read_text('utf-8'))
            sync_job(folder,state,capture=state['status'] not in ('running','starting'),database=database);count+=1
    return count

def summary(database=None):
    initialize(database)
    with connect(database) as db:
        return dict(requests=db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],
            pieces=db.execute('SELECT COUNT(*) FROM pieces').fetchone()[0],
            artifacts=db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0],
            stored_bytes=db.execute('SELECT COALESCE(SUM(size_bytes),0) FROM artifacts').fetchone()[0])

def export_backup(database=None):
    """Una instantánea consistente de un solo archivo, incluso si hay escrituras."""
    initialize(database)
    with tempfile.TemporaryDirectory(prefix='betotdg_sqlite_') as temporary:
        file=Path(temporary)/'archivo_creativo.sqlite3'
        with connect(database) as source:
            target=sqlite3.connect(file)
            try:source.backup(target)
            finally:target.close()
        return file.read_bytes()
