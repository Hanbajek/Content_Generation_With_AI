"""Decisiones creativas del modelo, separadas de preferencias y hechos del pedido."""
import copy
import re
from contrato_escena_fisica import build_contract, validate_contract
from compilar_prompt_visual import PREFIXES

VERSION = 'autonomous-art-direction-v1'
STYLE_NAMES = dict(photograph='photograph', photomontage='photomontage',
    illustration='illustration', abstract='abstract', mixed_media='photography illustration')


def policy(brief):
    facts = brief.get('datos_confirmados') or {}
    explicit = {k: facts[k] for k in ('concepto_visual', 'estilo_visual', 'color_palette') if facts.get(k)}
    # Evitar atribuir al usuario un estilo de respaldo de una etapa anterior.
    original = copy.deepcopy(brief)
    original.pop('style_keywords', None)
    physical = build_contract(original)
    return dict(version=VERSION, explicit_preferences=explicit,
        permitted_media=[physical['explicit_medium']] if physical['explicit_medium'] else list(PREFIXES),
        missing_decisions='The model chooses all unspecified visual decisions; never ask the user to design the flyer.',
        priority='Explicit user preferences, current communication purpose, institutional constraints, then creative reference principles.',
        factual_boundary='Creative scenes are illustrative proposals, not evidence of current venues, equipment, participants or benefits. Never add event facts or synthesize identity assets.')


def schema(brief):
    fields=dict(medium=dict(type='string', enum=policy(brief)['permitted_media']),
        concept_relation=dict(type='string', maxLength=180),
        focal_action=dict(type='string', maxLength=64),
        setting=dict(type='string', maxLength=40),
        scene_background_connection=dict(type='string', maxLength=180),
        typography_strategy=dict(type='string', maxLength=180),
        rationale=dict(type='string', maxLength=220))
    return dict(type='object', additionalProperties=False, properties=fields, required=list(fields))


def validate(value, brief):
    spec=schema(brief)
    if not isinstance(value,dict) or set(value)!=set(spec['required']):
        raise ValueError('Direccion de arte incompleta.')
    for key,rule in spec['properties'].items():
        item=value[key]
        if not isinstance(item,str) or not item.strip() or len(item)>rule.get('maxLength',len(item)):
            raise ValueError('Decision de arte vacia o demasiado larga: '+key)
        if 'enum' in rule and item not in rule['enum']:
            raise ValueError('Decision de arte incompatible con preferencias: '+key)
    for key in ('focal_action','setting'):
        phrase=value[key]
        # Guardia acotada para el fallo observado: los componentes de difusion
        # deben escribirse en ingles, no copiar frases espanolas del pedido.
        if not phrase.isascii() or re.search(r'\b(?:personas|estudiantes|compartiendo|conocimientos|espacio|academico|con|en|un|una|del|para)\b',phrase,re.I):
            raise ValueError('Art direction: write focal_action and setting in ENGLISH, not Spanish. Use complete short phrases, not truncated words. Other explanations may be Spanish.')
    original=copy.deepcopy(brief);original.pop('style_keywords',None)
    physical=build_contract(original)
    direction=dict(modalidad=value['medium'], elemento_dominante=value['focal_action'],
        entorno=value['setting'], escala_relativa=physical['scale'], secundarios=[],recursos_graficos=[])
    validate_contract(direction,physical,require_scale=True)
    from compilar_prompt_visual import component_issues
    from controles_escena import validate_text_policy
    if component_issues(direction):raise ValueError('La escena creativa contiene frases incompletas.')
    from contrato_brief_visual import build_visual_intent,validate_plan_intent
    validate_plan_intent(direction,build_visual_intent(brief))
    validate_text_policy(direction)
    return dict(version=VERSION, origin='model_proposal', user_preferences=policy(brief)['explicit_preferences'],
        event_facts_modified=False, pixels_verified=False)


INSTRUCTIONS = '''AUTONOMOUS ART DIRECTION: The user need only state what the flyer communicates. Do not require image, background, palette or layout instructions. Choose unspecified decisions creatively; respect explicit preferences. Defaults from earlier stages are hints, not user choices. Do not default every topic to a campus portrait, a lone object or photography. Base the visible action on the original communication request, not on incidental words of the generated copy. A cinema invitation needs a recognizable cinematic activity or metaphor; a generic meeting around a table does not communicate cinema. A call for socioeconomic support is not a workshop on building institutional strategies. Never invent a debate, lecture or programme merely to populate the scene.
Return art_direction as part of THIS same design proposal, not a later independent idea. Choose medium, concept_relation (briefly explain how the visible concept communicates this request), focal_action (short complete ENGLISH actor-action-object phrase, or a meaningful abstract composition), setting (short ENGLISH phrase), scene_background_connection, typography_strategy and rationale. Even when the user writes Spanish, focal_action and setting MUST be ENGLISH. Use brief complete phrases such as participants exchanging ideas or a shared learning space; never truncate words at a length limit. Explanations may be Spanish. Preserve a specific visible interaction when people or actions are essential. Do not replace an interaction by a comma-separated inventory of objects. A literal or metaphorical scene must serve THIS message; no need to add people to every flyer. No categorical approach label is needed: describe the actual relationship instead.
Coordinate scene_background_connection with the actual background and ornaments fields: choose colors, shapes, depth and rhythm as a whole. Typography strategy must be achievable with supplied units, emphasis, surfaces and region controls; no invented renderer features. Meaningful body units may be distributed, and panel/direct text may be mixed. Keep the dependency lower right and protect central subjects. Do not assert depicted settings are authentic university premises.
Reference graphic principles can inspire these decisions even when the user has not requested decoration. A simple background is valid when intentional. Do not invent dates, names, offices, requirements or links, nor generate institutional logos. Explicit restrictions win over novelty. Explain the relationship of the scene, background and typography rather than merely calling the proposal creative.'''
