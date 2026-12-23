from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parent
CORPUS_PATH = ROOT / "corpus" / "documentos_institucionales.json"
CACHE_DIR = ROOT / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
EMBEDDINGS_PATH = CACHE_DIR / "bge_m3_embeddings.npy"
METADATA_PATH = CACHE_DIR / "documentos_indexados.json"
MODEL_NAME = "@@BGE_MODEL@@"

def cargar_corpus():
    with open(CORPUS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def texto_para_embedding(doc):
    return f"Tipo: {doc.get('tipo', '')}. Título: {doc.get('titulo', '')}. Contenido: {doc.get('texto', '')}"

def cargar_indice(index_dir=None):
    embeddings_path=Path(index_dir)/EMBEDDINGS_PATH.name if index_dir else EMBEDDINGS_PATH
    metadata_path=Path(index_dir)/METADATA_PATH.name if index_dir else METADATA_PATH
    if not embeddings_path.exists() or not metadata_path.exists():
        raise FileNotFoundError("No existe el índice. Ejecuta primero: python 01_build_index.py")
    embeddings = np.load(embeddings_path)
    with open(metadata_path, "r", encoding="utf-8") as f:
        documentos = json.load(f)
    return embeddings, documentos

def recuperar(model, consulta, top_k=3,index_dir=None,exclude_ids=None):
    embeddings, documentos = cargar_indice(index_dir)
    query_embedding = model.encode([consulta], normalize_embeddings=True)[0]
    scores = embeddings @ query_embedding
    excluded=set(exclude_ids or [])
    blocked_groups={d.get('trace',{}).get('quality_group') for d in documentos if d.get('id') in excluded or d.get('trace',{}).get('source_id') in excluded}
    blocked_groups.discard(None)
    eligible=[int(i) for i in np.argsort(scores)[::-1] if documentos[int(i)].get('id') not in excluded and documentos[int(i)].get('trace',{}).get('source_id') not in excluded and documentos[int(i)].get('trace',{}).get('quality_group') not in blocked_groups]
    from contexto_siglas import acronyms
    import re
    terms=acronyms(consulta)
    # Una sigla institucional ubicua no debe ocultar otra más específica.
    terms={t for t in terms if sum(bool(re.search(r'\b'+re.escape(t)+r'\b',str(d.get('texto',''))+' '+str(d.get('titulo','')))) for d in documentos)<max(2,len(documentos)*.2)}
    exact=lambda i: sorted(t for t in terms if re.search(r'\b'+re.escape(t)+r'\b',str(documentos[i].get('texto',''))+' '+str(documentos[i].get('titulo',''))))
    # Dentro del subconjunto con sigla exacta se conserva el orden semántico.
    top_idx=sorted(eligible,key=lambda i:not bool(exact(i)))[:max(0,top_k)] if terms else eligible[:max(0,top_k)]
    return [{**documentos[i], "score": float(scores[i]),"retrieval_trace":dict(method='dense_with_exact_acronym_priority',exact_acronyms=exact(i),dense_rank=eligible.index(i)+1)} for i in top_idx]
