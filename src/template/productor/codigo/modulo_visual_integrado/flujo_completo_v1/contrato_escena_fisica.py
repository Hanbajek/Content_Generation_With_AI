"""Conservar restricciones visuales explícitas; no demuestra anatomía en píxeles."""
import re
import unicodedata
from tecnica_visual import requested_medium

VERSION = 'physical-scene-v1'


def normal(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value).casefold()) if not unicodedata.combining(c))


def build_contract(brief):
    facts=brief.get('datos_confirmados') or {}
    evidence=[dict(field=k,text=facts[k]) for k in ('concepto_visual','estilo_visual') if facts.get(k)]
    # Los estilos del brief son respaldo secundario solo cuando faltan las
    # preferencias originales. Nunca usar referencias ni texto del redactor.
    if not evidence and brief.get('style_keywords') and not brief.get('shared_design',{}).get('art_direction'):
        style=brief['style_keywords']
        evidence=[dict(field='style_keywords',text=' '.join(style) if isinstance(style,list) else style)]
    text=normal(' '.join(row['text'] for row in evidence))
    positive=[]
    for clause in re.split(r'[.;\n]',text):
        clause=re.sub(r'\b(?:sin|no|evitar|without)\s+(?:(?:un|una|el|la|any|a|the)\s+)?(?:comedor|cafeteria|urna|papeletas?|ballot box|gigante|oversized)\b','',clause)
        positive.append(clause)
    positive=' '.join(positive)
    positive=re.sub(r'\b(?:sin|no|evitar|without)\s+(?:(?:un|una|los|las|any)\s+)?(?:manos?|hands?|objetos?|props?)\s+(?:gigantes?|oversized)\b','',positive)
    setting='cafeteria' if re.search(r'\b(?:comedor|cafeteria|dining hall|canteen)\b',positive) else None
    electoral=bool(re.search(r'\b(?:papeleta\w*|vot\w*|elecci\w*|electoral\w*|ballot\w*)\b',positive+' '+normal(str(facts.get('tema','')))))
    ballot=bool(re.search(r'\b(?:urna|ballot box)\b',positive)) and electoral
    symbolic=bool(re.search(r'\b(?:gigante\w*|sobredimensionad\w*|oversized|giant)\b',positive))
    return dict(version=VERSION,source_evidence=evidence,setting=setting,ballot_box_required=ballot,
        explicit_medium=requested_medium(positive),symbolic_scale_requested=symbolic,
        scale='explicit symbolic scale' if symbolic else 'coherent relative scale',
        policy='Preserve the current visual request, not historical subjects. Keep full people and attached limbs; decorative geometry may overlap text outside the central scene. Stylization is allowed. No inferred giant hands or pedestal-sized props.')


def permitted_modes(brief, fallback):
    contract=build_contract(brief)
    # Decoraciones no autorizan por sí solas sustituir la técnica fotográfica.
    # Un fotomontaje pedido expresamente mantiene su opción y su entorno.
    if contract['explicit_medium']:return [contract['explicit_medium']]
    return fallback


def validate_contract(direction, contract, require_scale=False):
    all_text=normal(' '.join([direction.get('elemento_dominante',''),direction.get('entorno',''),*direction.get('secundarios',[])]))
    setting=normal(direction.get('entorno',''))
    problems=[]
    if contract['setting']=='cafeteria' and not re.search(r'\b(?:cafeteria|dining (?:hall|room|area)|canteen)\b',setting):
        problems.append('entorno: conservar el comedor como cafeteria, dining hall o canteen, no sustituirlo por un fondo grafico')
    if contract['ballot_box_required'] and not re.search(r'\b(?:ballot|voting)[ -]box\b',all_text):
        problems.append('elemento_dominante/entorno: representar una ballot box; urn es ambiguo y puede producir una vasija o pedestal')
    if contract['explicit_medium'] and direction.get('modalidad')!=contract['explicit_medium']:
        problems.append('modalidad: conservar '+contract['explicit_medium']+'; los adornos no autorizan sustituir la tecnica explicita')
    if direction.get('escala_relativa') is not None or require_scale:
        if direction.get('escala_relativa')!=contract['scale']:
            problems.append('escala_relativa: usar '+contract['scale']+' de acuerdo con el pedido actual')
    if not contract['symbolic_scale_requested'] and re.search(r'\b(?:giant|oversized|huge|floating|disembodied|detached)\s+(?:hands?|arms?|limbs?|ballot box)\b',all_text):
        problems.append('secundarios: no introducir manos aisladas o gigantes ni objetos desproporcionados sin solicitud explicita')
    if problems:raise ValueError('Contrato fisico de escena: '+'; '.join(problems)+'. Reescribe los componentes desde el pedido, sin cambiarlo ni recortar frases.')
    return dict(version=VERSION,accepted=True,contract=contract,pixels_verified=False)
