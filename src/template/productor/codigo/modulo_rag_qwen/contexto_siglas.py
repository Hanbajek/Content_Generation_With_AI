"""Definiciones explícitas del corpus; nunca importa la campaña histórica."""
import re
import unicodedata


def acronyms(text):
    # Respeta límites: SGA nunca coincide con SGDEA.
    return set(re.findall(r'\b[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9]{1,11}\b', text or ''))


def definitions(query, documents):
    requested=acronyms(query)
    found={}
    fold=lambda s: ''.join(c for c in unicodedata.normalize('NFD',s) if not unicodedata.combining(c))
    def matches(name,sigla):
        words=re.findall(r'[^\W\d_]+',name,flags=re.UNICODE)
        significant=[w for w in words if w.casefold() not in ('de','del','la','las','los','el','y','en','para')]
        return fold(sigla) in {fold(''.join(w[0] for w in group).upper()) for group in (words,significant)}
    def add(doc,sigla,name,citation):
        key=(sigla,fold(name.casefold()))
        row=found.setdefault(key,dict(sigla=sigla,denominacion=name,fuentes=[]))
        evidence=dict(id=doc.get('id'),fuente=doc.get('fuente'),cita=citation)
        if evidence not in row['fuentes']:row['fuentes'].append(evidence)
    for doc in documents:
        text=str(doc.get('texto') or '')
        for sigla in requested:
            pattern=rf'\b{re.escape(sigla)}\s*\(([^()\n]{{4,100}})\)'
            for match in re.finditer(pattern,text):
                name=match[1].strip()
                if matches(name,sigla):add(doc,sigla,name,match[0])
            # Forma inversa: escoger el sufijo mínimo cuyas iniciales coinciden.
            # No arrastrar prefijos como "Preinscripción", ni fechas o requisitos.
            for match in re.finditer(rf'([^\n:().!?;,]{{2,100}})\s*\({re.escape(sigla)}\)',text):
                prefix=match[1].rstrip()
                tokens=list(re.finditer(r'[^\W\d_]+',prefix,flags=re.UNICODE))
                for start in range(len(tokens)-1,max(-1,len(tokens)-13),-1):
                    name=prefix[tokens[start].start():].strip()
                    if matches(name,sigla):
                        add(doc,sigla,name,name+' ('+sigla+')');break
    # Una definición ambigua no se resuelve silenciosamente.
    return [row for (sigla,_),row in found.items() if sum(k[0]==sigla for k in found)==1]


def evidence_rows(data):
    # El catálogo se vuelve a derivar del índice local, no de un campo libre.
    from rag_utils import cargar_indice
    query=' '.join(str(data.get(k) or '') for k in ('tema','nombre','solicitud_original'))
    index=data.get('rag_index_dir')
    if not index:return []
    _,docs=cargar_indice(index)
    return definitions(query,docs)


def references(data):
    return ['DEFINICION INSTITUCIONAL DEL CORPUS: '+r['sigla']+' = '+r['denominacion']+
            '. Fuentes: '+', '.join(str(f['id']) for f in r['fuentes'])+
            '. Solo denominacion; no confirma plazos, enlaces, actividades ni condiciones actuales.'
            for r in evidence_rows(data)]
