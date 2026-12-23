"""Estructura trazable desde descripciones existentes; no equivale a vision de imagen."""
import re
import unicodedata

VERSION = 'reference-roles-v2'
ELECTIONS = r'\b(?:vot(?:ar|acion(?:es)?|ante(?:s)?|o(?:s)?)|elecci(?:on|ones)|electoral(?:es)?)\b'
GRAPHICS = {
    'text_panel': r'\b(?:recuadros?|panel(?:es)?|bloques? de texto)\b',
    'hierarchy': r'\b(?:titulo|jerarquia|letras grandes|texto grande|tipografia blanca de tamano)\b',
    'background': r'\b(?:degradad\w*|desvanec\w*|difuminad\w*|textura\w*)\b',
    'ornaments': r'\b(?:geometric\w*|figuras|curvas|diagonales|adornos|decorado|ornamentos)\b',
    'footer': r'\b(?:franja|banner|cinta informativa)\b',
}
LABELS = dict(text_panel='recuadro o panel de texto', hierarchy='jerarquía de título o texto grande',
              background='fondo con degradado, difuminado o textura',
              ornaments='figuras geométricas, curvas o adornos', footer='franja o banner')

def normal(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold()) if not unicodedata.combining(c))


def graphic_evidence(text):
    # No aprender estilo de una frase que es parte del contenido del afiche.
    description = re.sub(r'"[^"\n]*"|“[^”]*”|«[^»]*»', '', text)
    folded = normal(description)
    evidence = []
    for category, pattern in GRAPHICS.items():
        for match in re.finditer(pattern, folded):
            before = folded[max(0, match.start()-40):match.start()]
            if re.search(r'\b(?:sin|no|ausencia de)\b[^.;\n]{0,35}$', before):
                continue
            evidence.append(dict(observation=category, description_excerpt=match.group()))
            break
    return evidence


def graphic_context(ref):
    """Solo las categorías observadas; el texto histórico queda en la traza RAG."""
    return ref.get('reference_graphics_text', ref.get('text', ''))


def model_reference(ref):
    return dict(id=ref['id'], role=ref.get('reference_role', 'legacy_historical'),
                description=graphic_context(ref),
                permitted_use=ref.get('reference_permitted_use', 'historical design only; never current facts'))

def structural_brief(brief, retrieval):
    kind = normal(brief['tipo_pieza'])
    ignored={'pieza','universidad','nacional','convocatoria','convocatorias','afiche','publicacion','invitacion','vertical','horizontal','cuadrado','institucional','campana','conversatorio','participar','participa','participacion','estudiantes','estudiantil','universitarios','comunidad'}
    tokens = [w for w in re.findall(r'\w+', normal(kind+' '+brief['tema_visual'])) if len(w)>4 and w not in ignored]
    anchors=[w for w in re.findall(r'\w+',kind) if len(w)>4 and w not in ignored] or tokens
    election_request = bool(re.search(ELECTIONS, normal(kind+' '+brief['tema_visual'])))
    def score(ref):
        text = normal(ref['text'])
        relevance = sum(1 for word in set(tokens) if word[:6] in text)
        primary = sum(1 for word in set(anchors) if word[:6] in text[:600])
        if election_request:
            # Votar y votación no comparten el prefijo de seis letras anterior.
            # Elección no equivale a selección: respetar límites de palabra.
            primary = int(bool(re.search(ELECTIONS, text[:600])))
            relevance = primary
        if 'convocatoria' in kind and any(w in text for w in ('premiacion', 'gala ', 'reconocimiento')):
            relevance -= 2
        return primary,relevance,ref.get('score_final',0)
    # Idempotente al reanudar: recuperar el conjunto original, no solo la
    # selección ya filtrada. No mutar objetos del llamador ni duplicar IDs.
    unique = {r['id']:r for r in reversed(retrieval.get('original_results', retrieval['results']))}
    ordered=sorted(unique.values(),key=score,reverse=True)
    thematic=[r for r in ordered if score(r)[0]>0 and score(r)[1]>0][:2]
    evidence_by_id={r['id']:graphic_evidence(r['text']) for r in ordered}
    def style_quality(ref):
        categories={row['observation'] for row in evidence_by_id[ref['id']]}
        enough=len(categories)>=3 and bool(categories & {'text_panel','hierarchy'}) and bool(categories & {'background','ornaments'})
        return enough, len(categories), ref.get('score_final',0)
    styles=sorted((r for r in ordered if r not in thematic and style_quality(r)[0]),key=style_quality,reverse=True)
    selected=thematic[:]
    signatures=set()
    for ref in styles:
        signature=tuple(row['observation'] for row in evidence_by_id[ref['id']])
        if signature in signatures:
            continue
        selected.append(ref); signatures.add(signature)
        if len(selected)>= (3 if thematic else 2):
            break
    chosen=[]
    for ref in selected:
        role='thematic' if ref in thematic else 'style'
        evidence=evidence_by_id[ref['id']]
        # Se conservan la descripción y el recurso originales para inspección;
        # los consumidores del modelo reciben graphic_context, no el anuncio.
        chosen.append(dict(ref,reference_role=role,reference_selection_version=VERSION,
            reference_graphics_text='; '.join(LABELS[row['observation']] for row in evidence),
            reference_permitted_use=('related theme and graphic treatment' if role=='thematic' else 'graphic treatment only; different topic is not evidence for scene or facts'),
            reference_graphic_evidence=evidence))
    evidence = []; votes = dict(top=0, left=0, right=0, bottom=0); panels = 0
    for ref in chosen:
        text = ref['text']; folded = normal(text)
        for observation in evidence_by_id[ref['id']]:
            evidence.append(dict(reference_id=ref['id'],role=ref['reference_role'],**observation))
            if observation['observation']=='text_panel':panels+=1
        title_sentences=' '.join(sentence for sentence in re.split(r'[.;\n]',folded) if 'titulo' in sentence)
        for position, expressions in dict(top=('parte superior','arriba'), left=('parte izquierda','lado izquierdo'), right=('parte derecha','lado derecho'), bottom=('parte inferior','abajo')).items():
            votes[position] += sum(title_sentences.count(s) for s in expressions)
    return dict(method='Heuristica sobre descripciones del indice; no analisis nuevo de pixeles ni copia de una plantilla.',version=VERSION,
                references=[r['id'] for r in chosen], observations=evidence,
                reference_review_required=not bool(chosen),
                thematic_reference_ids=[r['id'] for r in thematic],style_reference_ids=[r['id'] for r in chosen if r['reference_role']=='style'],
                scene_reference_available=bool(thematic),
                selection_rule='Tema: afinidad en los primeros 600 caracteres y familias de votación/elección. Estilo: al menos tres señales gráficas descritas, incluyendo estructura y fondo/adornos. Máximo tres referencias; sin completar cupos con anuncios genéricos.',
                warnings=[] if thematic else ['No hay referencia temática: la escena debe basarse en el pedido actual, sin importar objetos o contenido de las referencias de estilo.'],
                candidate_reviews=[dict(id=r['id'],thematic_match=score(r)[0]>0 and score(r)[1]>0,
                    style_eligible=style_quality(r)[0],graphic_evidence=evidence_by_id[r['id']],
                    selected_role=next((s['reference_role'] for s in chosen if s['id']==r['id']),None)) for r in ordered],
                excluded_reference_ids=[r['id'] for r in ordered if r['id'] not in {s['id'] for s in chosen}],
                preferred_text_position=max(votes,key=votes.get) if any(votes.values()) else 'top',
                text_panels=True, panels_observed_in_references=panels,
                panel_decision='Paneles editables solicitados para este prototipo; no son una regla general de la Universidad.',
                reference_weight='Preferencias de composicion; ninguna referencia historica confirma hechos del evento.',
                institutional_validation='pending'), chosen
