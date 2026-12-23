"""Trasladar componentes literales del plan al prompt sin omisiones ni truncado."""
import re
from tecnica_visual import requested_medium


PREFIXES = dict(photograph='Photograph',
    photomontage='Editorial photomontage, realistic photographic subject, layered graphic backdrop',
    illustration='Editorial illustration, drawn linework',
    abstract='Abstract graphic composition', mixed_media='Mixed media editorial composition')


def component_issues(direction):
    """Señalar campos incompletos con el mismo criterio del compilador."""
    values=[('elemento_dominante',direction.get('elemento_dominante')),
            ('entorno',direction.get('entorno'))]
    for key in ('secundarios','recursos_graficos'):
        items=direction.get(key,[])
        if isinstance(items,list):values += [(f'{key}[{i}]',v) for i,v in enumerate(items)]
    issues=[]
    for field,value in values:
        if not isinstance(value,str) or not value.strip():
            issues.append(dict(field=field,value=value,reason='empty_component'))
        elif re.search(r'\b(?:the|a|an|with|in|of|and|or|to)\s*[,.]?\s*$',value,re.I):
            issues.append(dict(field=field,value=value,reason='incomplete_phrase'))
    return issues


def allowed_modes(style):
    medium = requested_medium(style)
    if medium == 'photograph':
        text = ' '.join(style) if isinstance(style, list) else str(style)
        strict = re.search(r'sin (?:efectos|montaje)|solo fotograf|documental|unaltered|no montage', text, re.I)
        return ['photograph'] if strict else ['photograph', 'photomontage']
    return [medium] if medium else list(PREFIXES)


def compile_visual_prompt(direction, palette, tokenizers, style, shared_design=False):
    from controles_escena import validate_controls,validate_text_policy
    controls=validate_controls(direction)
    from estructura_escena import validate_structure
    structure=validate_structure(direction)
    delegated=[]
    if shared_design:
        from diseno_compartido import scene_contract
        scene_contract(direction)
        # La reserva editorial se ejecuta en la region medida, fuera de la escena.
        delegated=[dict(id=k,text=v,executor='shared_layout') for k,v in structure if k=='zona_editorial']
        structure=[(k,v) for k,v in structure if k!='zona_editorial']
    validate_text_policy(direction)
    mode = direction.get('modalidad')
    if mode not in allowed_modes(style):
        raise ValueError('Modalidad incompatible con la tecnica solicitada: ' + str(mode))
    issues=component_issues(direction)
    if issues:
        issue=issues[0];key=issue['field']
        label={'elemento_dominante':'dominant','entorno':'setting'}.get(key,key)
        if issue['reason']=='empty_component':raise ValueError('Componente visual vacio: '+label)
        raise ValueError('Componente visual incompleto: '+label+'. Completa o abrevia la frase sin dejar articulos ni conectores al final.')
    components = [('medium', PREFIXES[mode]), ('dominant', direction['elemento_dominante'])]
    components += controls
    components += structure
    scale=direction.get('escala_relativa')
    if scale:
        if scale not in ('coherent relative scale','explicit symbolic scale'):raise ValueError('Control de escala relativa invalido.')
        components.append(('relative_scale',scale))
    components += [('secondary_' + str(i), value) for i, value in enumerate(direction['secundarios'], 1)]
    components += [('setting', direction['entorno'])]
    components += [('graphic_' + str(i), value) for i, value in enumerate(direction['recursos_graficos'], 1)]
    components += [('palette', ', '.join(palette) + ' palette')] if palette else []
    for key, value in components:
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Componente visual vacio: ' + key)
    # Relacionar los componentes en una oración: una bolsa de etiquetas puede
    # convertir los secundarios y la paleta en un patrón sin protagonista.
    prompt = PREFIXES[mode] + (' of ' if structure else ' showing ') + direction['elemento_dominante'].strip()
    if controls:
        prompt += ', ' + ', '.join(value for _,value in controls)
    if structure:
        prompt += ', ' + ', '.join(value for _,value in structure)
    if scale:prompt+=', '+scale
    if direction['secundarios']:
        prompt += ', with ' + ' and '.join(v.strip() for v in direction['secundarios']) + ('' if structure else ' as supporting details')
    prompt += (', ' if structure else ', set against ') + direction['entorno'].strip()
    if direction['recursos_graficos']:
        prompt += (', background: ' if structure else ', background with ') + ' and '.join(v.strip() for v in direction['recursos_graficos'])
    if palette:
        prompt += (', ' if structure else ', in a ') + ', '.join(palette) + ' palette'
    lengths = [len(t(prompt)['input_ids']) for t in tokenizers]
    if max(lengths) > 77:
        costs = {key: max(len(t(value)['input_ids']) for t in tokenizers) for key, value in components}
        raise ValueError(f'El plan completo ocupa {max(lengths)} tokens CLIP (maximo 77). Abrevia las frases INGLESAS de TODOS los componentes, sin omitirlos. Costes aproximados: {costs}. Maximo dos secundarios y dos recursos; no redactes prompt libre.')
    return prompt, dict(version='shared-scene-components-v1' if shared_design else 'continuous-scene-editorial-v5' if structure else 'explicit-framing-v4' if controls else 'connected-components-v3-background', mode=mode, components=[dict(id=k,text=v.strip()) for k,v in components],
                        clip_token_lengths=lengths, omitted_components=[], truncated=False,**(dict(delegated_controls=delegated) if shared_design else {}))
