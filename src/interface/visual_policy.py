"""Distinguir escena integrada y collage sin equiparar pluralidad con viñetas."""
import re,unicodedata

def plain(text):
    return ''.join(c for c in unicodedata.normalize('NFD',text.casefold()) if not unicodedata.combining(c))

def explicit_collage(text):
    for clause in re.split(r'[.;,\n]',plain(text)):
        for match in re.finditer(r'\b(?:collage|mosaico|diptico|triptico|split screen|contact sheet)\b',clause):
            prefix=clause[:match.start()]
            if re.search(r'\b(?:sin|no|evita|evitar|without|avoid)\b(?:\s+\w+){0,5}\s*$',prefix):continue
            return True
    return False

def resolve(data):
    requested=data['scenes'];legacy=requested in ('multiple','single')
    if legacy:requested='integrated'
    explicit=explicit_collage(data['prompt']+'\n'+data['visual_notes'])
    if requested=='integrated' and (data['style']=='collage' or explicit):
        raise ValueError('Seleccionaste una imagen integrada, pero el texto pide un collage. Elige una de las dos opciones para aclarar la solicitud.')
    mode='collage' if requested=='collage' or data['style']=='collage' or (requested=='auto' and explicit) else 'integrated'
    return dict(version='guided-visual-structure-2',mode=mode,
        source='explicit_collage_selection' if requested=='collage' or data['style']=='collage' else 'explicit_collage_text' if explicit and mode=='collage' else 'integrated_selection' if requested=='integrated' else 'integrated_default',
        allowed_structures=['intentional collage'] if mode=='collage' else ['single continuous scene'],
        multiple_subjects_allowed=True,medium=data['style'] if data['style']!='collage' else 'auto',
        legacy_scene_choice_updated=legacy,pixels_verified=False)

def validate_plan(plan,contract):
    direction=plan.get('direccion_visual',plan)
    if direction.get('estructura_escena') not in contract['allowed_structures']:
        raise ValueError('La estructura del plan contradice la elección de imagen integrada o collage. Corregir el plan antes de generar la imagen.')
    if contract['mode']=='integrated':
        parts=[direction.get('elemento_dominante',''),direction.get('entorno',''),*direction.get('secundarios',[]),*direction.get('recursos_graficos',[])]
        if explicit_collage(' '.join(parts)):
            raise ValueError('El plan declara una imagen integrada pero describe un collage en sus componentes. Usar un entorno continuo con sus personajes y objetos.')
    return dict(status='passed_plan_contract',version=contract['version'],mode=contract['mode'],structure=direction['estructura_escena'],pixels_verified=False)

def install_scene_contract(contract):
    """Restricción del decodificador y validación dentro de los reintentos nativos."""
    import estructura_escena as structure
    import brief_escena as scene
    structure.allowed_structures=lambda style=None,brief=None:list(contract['allowed_structures'])
    original_messages=scene.scene_messages;original_validate=scene.validate_direction
    def messages(brief):
        prompt,refs=original_messages(brief)
        if contract['mode']=='integrated':
            prompt+='\nCURRENT USER STRUCTURE CONTRACT: single continuous scene. ONE unified visual environment fills the image region; several people, objects, actions and symbolic details may share this continuous environment. Never split into separate photos, panels or vignettes. Let the requested medium remain photographic, illustrated or symbolic; multiple subjects do not determine the medium. Ornaments and a rich connected background are allowed. Do not turn prohibition wording into objects or positive scene components.'
        else:prompt+='\nCURRENT USER STRUCTURE CONTRACT: intentional collage explicitly requested. Separate visual scenes are allowed. Retain the requested medium; a collage does not require photorealism.'
        return prompt,refs
    def validate(value,refs,require_controls=False,require_structure=False):
        result=original_validate(value,refs,require_controls,require_structure)
        validate_plan(value,contract)
        return result
    scene.scene_messages=messages;scene.validate_direction=validate
