"""Estructura y reserva editorial del brief; no certifica los píxeles generados."""
import re
import unicodedata

VERSION='continuous-scene-editorial-space-v1'
STRUCTURE_CONTROLS={
    'estructura_escena':['single continuous scene','intentional collage'],
    'ubicacion_principal':['subject on left','subject on right','subject above','subject below','centered subject'],
    'zona_editorial':['quiet left background','quiet right background','quiet upper background','quiet lower background','no reserved zone']}

def allowed_structures(style=None,brief=None):
    brief=brief or {};facts=brief.get('datos_confirmados') or {}
    # Las referencias recuperadas no autorizan a convertir una escena en mosaico.
    texts=[facts.get('concepto_visual',''),facts.get('estilo_visual','')]
    texts.extend(style if isinstance(style,list) else [style or ''])
    explicit=[]
    for text in texts:
        folded=''.join(c for c in unicodedata.normalize('NFD',str(text).casefold()) if not unicodedata.combining(c))
        for clause in re.split(r'[.;\n]',folded):
            # "Collage sin texto" permite collage; "sin collage" no lo permite.
            clause=re.sub(r'\b(?:sin|no|without|avoid|evitar)\s+(?:(?:quiero|usar|un|una|el|ningun|ninguna|any|a)\s+)*(?:collage|mosaico|mosaic|diptych|triptych|diptico|triptico|split screen)\b','',clause)
            explicit.append(clause)
    collage=any(re.search(r'\b(?:collage|mosaico|mosaic|diptych|triptych|diptico|triptico|split screen)\b',t) for t in explicit)
    return STRUCTURE_CONTROLS['estructura_escena'][:] if collage else ['single continuous scene']

def validate_structure(direction,required=False,allowed=None):
    present=[key for key in STRUCTURE_CONTROLS if key in direction]
    if not present and not required:return []  # Lectura compatible de planes históricos.
    for key,values in STRUCTURE_CONTROLS.items():
        if direction.get(key) not in values:raise ValueError('Falta un control válido de '+key+'. Opciones: '+', '.join(values))
    if allowed is not None and direction['estructura_escena'] not in allowed:
        raise ValueError('El collage no fue solicitado: conserva una escena continua con sus detalles de fondo, sin dividirla en escenas independientes.')
    conflicts={'quiet left background':'subject on left','quiet right background':'subject on right',
        'quiet upper background':'subject above','quiet lower background':'subject below'}
    zone=direction['zona_editorial'];position=direction['ubicacion_principal']
    if conflicts.get(zone)==position:
        raise ValueError('La zona editorial y el sujeto principal ocupan el mismo lado. Cambia la ubicación o la reserva para no tapar al protagonista.')
    if direction['estructura_escena']=='single continuous scene':
        visual=' '.join([direction.get('elemento_dominante',''),direction.get('entorno',''),*direction.get('secundarios',[]),*direction.get('recursos_graficos',[])])
        if re.search(r'\b(?:collage|diptych|triptych|split[- ]screen|contact sheet|disjoint scenes|multiple separate scenes)\b',visual,re.I):
            raise ValueError('La escena continua contradice un componente que pide collage o escenas separadas. Mantén el montaje gráfico como fondo conectado.')
    return [(key,direction[key]) for key in STRUCTURE_CONTROLS]

def compile_negative_prompt(direction,medium_negative,protect_faces,tokenizers):
    prompt='text, letters, numbers, logo, watermark, blurry, deformed anatomy, extra limbs, extra fingers'
    if protect_faces:prompt+=', covered faces'
    if direction.get('escala_relativa')=='coherent relative scale':
        prompt+=', oversized hands, detached limbs'
    if direction.get('estructura_escena')=='single continuous scene':
        prompt+=', collage, split screen, diptych, triptych, contact sheet, disjoint scenes'
    if medium_negative:prompt+=', '+medium_negative
    lengths=[len(t(prompt)['input_ids']) for t in tokenizers]
    if max(lengths)>77:raise ValueError('El prompt negativo excede 77 tokens CLIP; no se permite truncado silencioso.')
    return prompt,dict(version=VERSION,clip_token_lengths=lengths,truncated=False,
        scope='Instrucciones para difusión; no demuestra continuidad, ausencia de texto ni espacio libre en la imagen.')
