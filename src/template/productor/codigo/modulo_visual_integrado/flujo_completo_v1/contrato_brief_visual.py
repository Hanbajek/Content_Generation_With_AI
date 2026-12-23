"""Intención comunicativa de la imagen, separada de logística y maquetación."""
import re
import unicodedata

VERSION = 'activity-first-brief-v3'


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if not unicodedata.combining(c))


def build_visual_intent(brief):
    if __package__:
        from .politica_integracion_visual import integration_policy,graphical_treatment_requested
    else:
        from politica_integracion_visual import integration_policy,graphical_treatment_requested
    facts = brief.get('datos_confirmados') or {}
    def field(key, fallback=''):
        return str(facts.get(key) or fallback or '').strip()
    purpose = field('objetivo')
    concept = field('concepto_visual')
    topic=field('tema',brief.get('tema_visual',''))
    definitions=brief.get('definiciones_institucionales') or []
    if definitions:
        topic+='; '+ '; '.join(r['sigla']+' = '+r['denominacion'] for r in definitions)
    from proposito_textual import contract as purpose_contract
    return dict(version=VERSION,contrato_proposito=purpose_contract(dict(facts,tema=topic)),
        tema=topic,
        tema_conceptual=topic,
        actividad_a_comunicar=dict(tipo=field('tipo_pieza',brief.get('tipo_pieza','')),
            proposito=purpose,publico=field('publico_objetivo',brief.get('publico_objetivo','')),
            detalles_confirmados=field('informacion_adicional')),
        tipo=field('tipo_pieza', brief.get('tipo_pieza', '')),
        proposito_confirmado=purpose,
        accion_participacion_confirmada=field('accion_participacion'),
        publico=field('publico_objetivo', brief.get('publico_objetivo', '')),
        concepto_visual_del_usuario=concept,
        integracion_visual=integration_policy(),
        tratamiento_grafico_solicitado=graphical_treatment_requested(brief),
        texto_redactado_como_contexto=dict(titulo=brief.get('titulo', ''), descripcion=brief.get('descripcion', ''),
            provenance='Texto generado o proporcionado para orientar el mensaje; no confirma hechos nuevos.'),
        campos_pendientes=[key for key,value in [('objetivo',purpose),('concepto_visual',concept)] if not value],
        policy=dict(missing_visual_concept='El modelo puede proponer una escena pertinente sin pedir al usuario que diseñe la imagen.',
            activity_priority='La actividad orienta qué sucede en la escena; el tema orienta contexto y detalles. Pertenecer al ámbito académico no basta para justificar un laboratorio u otro escenario.',
            hierarchy='Un elemento dominante por escala o contraste; secundarios relacionados y subordinados, no un patrón repetido.',
            action='Una acción principal concreta y físicamente coherente; no una colección de acciones inconexas.',
            background='Entorno y recursos gráficos conectados al tema; el fondo acompaña sin ocultar protagonista ni objeto principal.',
            historical_references='Orientan tratamiento, no aportan actividades, organizadores ni hechos actuales.',
            separate_composition_fields=['fecha','hora','lugar','dependencia','enlaces','identificador'],
            optional_elements='No obliga a incluir personas, CTA, logística ni un número fijo de adornos.'))


def validate_plan_intent(direction, intent):
    """Controles acotados sobre dos desvíos ya observados; no auditor semántico."""
    # Solo hechos pertinentes del pedido pueden respaldar estas asociaciones.
    fields = [intent.get(k, '') for k in ('tema','tipo','proposito_confirmado','publico','concepto_visual_del_usuario')]
    clauses = [normalized(c) for field in fields for c in re.split(r'[.!?;\n]', field) if c.strip()]
    affirmative = ' '.join(c for c in clauses if not re.search(r'\b(?:sin|no|evitar|excluir)\b', c))
    visual = normalized(' '.join([direction.get('elemento_dominante',''),direction.get('entorno',''),
                                 *direction.get('secundarios',[]),*direction.get('recursos_graficos',[])]))
    # Regresión concreta: confundir intercambio pedagógico con práctica de
    # laboratorio. No es una prohibición de microscopios ni de metáforas.
    activity=intent.get('actividad_a_comunicar',{})
    activity_text=normalized(' '.join(str(activity.get(k,'') or '') for k in ('tipo','proposito')))
    topical_fields=[intent.get('tema_conceptual',intent.get('tema','')),intent.get('concepto_visual_del_usuario','')]
    topical=' '.join(normalized(c) for field in topical_fields for c in re.split(r'[.!?;\n]',field)
                     if not re.search(r'\b(?:sin|no|evitar|excluir)\b',normalized(c)))
    exchange=bool(re.search(r'charla|conversa|reflexi|seminario|debate|conferencia|simposio',activity_text))
    lab=bool(re.search(r'\b(?:microscopes?|laboratory|laboratories|lab|test tubes?|petri|microscop\w*|laboratorio\w*)\b',visual))
    science=bool(re.search(r'microscop|laboratorio|biolog|quimic|fisica|experimen|biomedic|microbi|scientific|microscopy|chemistry|physics',topical))
    represented_exchange=bool(re.search(r'\b(?:discuss\w*|dialog\w*|debating|presenting|lectur\w*|speaker|audience|exchange of ideas|convers\w*)\b',visual))
    if exchange and lab and not science and not represented_exchange:
        raise ValueError('Asociación académica insuficiente: la actividad confirmada es intercambio o reflexión, pero la escena solo representa práctica de laboratorio. El tema y el concepto actual no justifican ese salto. Cambia la acción o propón una metáfora claramente ligada al propósito; no basta situar a un estudiante en una universidad. No es necesario representar siempre la misma charla literal.')
    families = [
        ('premiacion', r'\b(?:medals?|troph\w*|podiums?|awards?|medallas?|trofeos?|podios?)\b',
         r'\b(?:premi\w*|reconocimiento\w*|ganador\w*|medall\w*|trofe\w*|award\w*|troph\w*|podium\w*)\b'),
        ('graduacion', r'\b(?:graduat\w*|diplomas?|graduad\w*|graduacion\w*)\b',
         r'\b(?:gradu\w*|egresad\w*|diplom\w*|commencement)\b')]
    checked=['laboratorio_por_asociacion_academica']
    cinema=intent.get('contrato_proposito',{}).get('cinema_without_discussion',False)
    meeting=bool(re.search(r'\b(?:meeting|conference table|exchange ideas|exchange of ideas|discuss\w*|analysis|reunion)\b',visual))
    film=bool(re.search(r'\b(?:watch\w*|projection|projector|screening|film reels?|filmstrips?|movie screens?|cinema seats?|film frames?|proyeccion)\b',visual))
    if cinema and meeting and not film:
        raise ValueError('La invitacion al cine se representa solo como una reunion o analisis. Proponer una escena o metafora cinematografica reconocible; no inventar un cineforo. Conservar estilo, paleta y adornos pertinentes.')
    checked.append('cine_no_sustituido_por_reunion')
    for label,pattern,support in families:
        if re.search(pattern,visual) and not re.search(support,affirmative):
            fields_to_check=[('elemento_dominante',direction.get('elemento_dominante','')),('entorno',direction.get('entorno',''))]
            fields_to_check += [(f'secundarios[{i}]',s) for i,s in enumerate(direction.get('secundarios',[]))]
            fields_to_check += [(f'recursos_graficos[{i}]',s) for i,s in enumerate(direction.get('recursos_graficos',[]))]
            rejected=[f'{key}={value!r}' for key,value in fields_to_check if re.search(pattern,normalized(value))]
            raise ValueError('El brief no respalda imagenes de '+label+'. Componentes que debes cambiar o eliminar: '+', '.join(rejected)+'. Conserva los otros componentes pertinentes. Si el secundario no aporta, elimina ese secundario en lugar de inventar otro dato. No repitas los componentes rechazados.')
        checked.append(label)
    return dict(version=VERSION,checked_associations=checked,
                scope='Controles lexicos para desvios conocidos; no certifican pertinencia completa ni cumplimiento visual.')
