"""No introducir cifras en una revisión de un pedido que no aportó ninguna.

La restricción es acotada: no sustituye auditoría semántica ni valida cifras
cuando sí se aportaron. No toca pesos ni requiere cambiar paquetes.
"""
import hashlib
import json
import re

FACT_FIELDS=('tema','nombre','fecha','hora','lugar','publico_objetivo','dependencia','sede','objetivo','accion_participacion','informacion_adicional','informacion_pieza','actividades','contenido_referencia','solicitud_original')


def numeric_block_required(data):
    source=' '.join(str(data.get(k) or '') for k in FACT_FIELDS)
    return not data.get('usar_datos_historicos') and not any(c.isdigit() for c in source)


def numeric_generation_options(tokenizer,data):
    if not numeric_block_required(data):
        return {},dict(active=False,reason='El pedido aporta cifras o permite antecedentes; se conserva la validacion factual.')
    # El vocabulario BPE representa bytes con símbolos como ³ dentro de ó.
    # isdigit() sobre esas piezas bloquearía tildes: filtrar solo 0..9 ASCII.
    ids=sorted({identifier for piece,identifier in tokenizer.get_vocab().items() if any('0'<=c<='9' for c in piece)})
    digest=hashlib.sha256(json.dumps(ids,separators=(',',':')).encode('ascii')).hexdigest()
    return (dict(bad_words_ids=[[identifier] for identifier in ids]) if ids else {}),dict(
        version='unprovided-numeric-tokens-v1',active=bool(ids),forbidden_token_count=len(ids),ids_sha256=digest,
        scope='Cifras en tokens cuando el pedido no aporta ninguna; no bloquea numeros escritos con palabras ni sustituye la auditoria.',
        ascii_digits_only=True,weights_modified=False)


def grounded_revision_options(tokenizer,data):
    """Añadir niveles académicos no aportados solo en inscripciones sin público.

    Se conservan los casos con público explícito o antecedentes elegidos. No es
    un clasificador semántico; las demás condiciones siguen en la auditoría.
    """
    options,numeric=numeric_generation_options(tokenizer,data)
    sequences=list(options.get('bad_words_ids',[]));blocked=[]
    from proposito_textual import contract
    source=' '.join(str(data.get(k) or '') for k in FACT_FIELDS).casefold()
    if not data.get('usar_datos_historicos') and not data.get('publico_objetivo') and contract(data)['communication_action']=='registration_notice':
        for level in ('pregrado','posgrado'):
            if re.search(r'\b'+level+r's?\b',source):continue
            blocked.append(level)
            for word in (level,level+'s'):
                for form in (word,word.capitalize(),word.upper(),' '+word,' '+word.capitalize(),' '+word.upper()):
                    ids=tokenizer.encode(form,add_special_tokens=False)
                    if ids and ids not in sequences:sequences.append(ids)
    result=dict(bad_words_ids=sequences) if sequences else {}
    return result,dict(version='grounded-revision-tokens-v2',numeric=numeric,blocked_unprovided_academic_levels=blocked,
        forbidden_sequence_count=len(sequences),weights_modified=False,
        scope='Restricciones acotadas de generacion; el resultado requiere validacion factual completa.')
