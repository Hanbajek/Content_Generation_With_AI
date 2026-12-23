"""Memoria de rechazos: evidencia persistente, no entrenamiento ni fuente factual."""
import hashlib
import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent/'memoria'/'rechazos.sqlite3'
POLICY = 'memoria-editorial-v1'
GUIDANCE = {
    'distribucion': 'Distribuye la información: no repitas título, cuerpo ni CTA. Los datos logísticos confirmados que ya tienen cuadro propio no se repiten en la prosa. Conserva los detalles útiles en su campo correspondiente.',
    'factual': 'Comprueba cada afirmación contra los datos actuales. No añadas público, trámites, organizadores, condiciones o servicios de las referencias de estilo.',
    'cobertura': 'Conserva los detalles confirmados requeridos para comprender el mensaje; acortar no debe eliminar información necesaria.',
    'formato': 'Devuelve exclusivamente el objeto JSON solicitado, con los tipos y campos del contrato.',
    'titulo': 'El título debe identificar el asunto confirmado, sin inventar denominaciones ni cambiar nombres aportados.',
}


def canonical(value):
    return ''.join(c for c in unicodedata.normalize('NFD',str(value).casefold()) if not unicodedata.combining(c))


def signature(data):
    # Fechas, lugares y textos rechazados nunca forman recomendaciones futuras.
    return canonical(' '.join(str(data.get(k) or '') for k in
                             ('tipo_pieza','tema','objetivo','informacion_adicional')))


def tokens(text):
    stop = {'para','una','que','con','del','las','los','por','como','pieza','universidad','universitaria','sobre','quiero'}
    return set(re.findall(r'[a-z0-9]{3,}',canonical(text)))-stop


def categories(errors):
    text=canonical(' '.join(map(str,errors)))
    found=[]
    for key,pattern in (
        ('distribucion',r'distribucion|repite|repetici|duplic'),
        ('factual',r'factual|no.respald|sin.respaldo|no.confirmad|invent'),
        ('cobertura',r'omite|omision|cobertura|missing_confirmed|falta.*dato'),
        ('formato',r'json|formato|objeto|parse|claves|campo.*tipo'),
        ('titulo',r'titulo|encabezado')):
        if re.search(pattern,text):found.append(key)
    return found


class Memory:
    def __init__(self,path=DEFAULT_DB):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, run TEXT NOT NULL,
                signature TEXT NOT NULL, event TEXT NOT NULL, categories TEXT NOT NULL,
                evidence TEXT NOT NULL, policy TEXT NOT NULL)''')
            db.execute('CREATE INDEX IF NOT EXISTS events_created ON events(created)')

    @contextmanager
    def connect(self):
        connection=sqlite3.connect(self.path,timeout=15)
        try:
            with connection:yield connection
        finally:
            connection.close()

    def record(self,data,content,errors,run,candidate=None,event='rejected'):
        evidence=dict(input=data,content=content,errors=list(errors),candidate=candidate)
        payload=json.dumps(evidence,ensure_ascii=False,sort_keys=True)
        identifier=hashlib.sha256((str(run)+event+payload).encode('utf-8')).hexdigest()
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?)',(
                identifier,datetime.now(timezone.utc).isoformat(),str(run),signature(data),event,
                json.dumps(categories(errors)),payload,POLICY))
        return identifier

    def recall(self,data,limit=4):
        query=signature(data); query_tokens=tokens(query)
        selected=[]; tips=[]
        with self.connect() as db:
            rows=db.execute("SELECT id,signature,categories FROM events WHERE event='rejected' ORDER BY created DESC LIMIT 1000").fetchall()
        ranked=[]
        for identifier,previous,codes in rows:
            previous_tokens=tokens(previous)
            score=len(query_tokens & previous_tokens)/max(1,len(query_tokens | previous_tokens))
            if query==previous:score=1.0
            if score>=0.25:ranked.append((score,identifier,json.loads(codes)))
        for score,identifier,codes in sorted(ranked,key=lambda row:row[0],reverse=True):
            additions=[k for k in codes if k in GUIDANCE and k not in tips]
            if not additions:continue
            tips.extend(additions)
            selected.append(dict(id=identifier,similarity=round(score,3),categories=additions))
            if len(selected)>=limit:break
        guidance=[GUIDANCE[k] for k in tips]
        return dict(policy=POLICY,database=str(self.path),matches=selected,guidance=guidance,
                    scope='Pautas preventivas; no hechos, reglas oficiales ni aprobación. Los controles siguen activos.')


def feedback(recalled):
    tips=recalled.get('guidance',[])
    if not tips:return ''
    return 'Memoria preventiva de rechazos similares. Prioridad: datos actuales y contrato. No reutilices hechos anteriores.\n'+'\n'.join('- '+tip for tip in tips)
