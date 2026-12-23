"""Conservar la tecnica explicita del brief en el prompt de difusion."""
import re
import unicodedata

def medium_matches(requested,observed):
    if requested is None:return None
    if observed in (None,'uncertain'):return None
    return observed in dict(photograph={'photograph'},photomontage={'photomontage','mixed_media'},illustration={'illustration'},abstract={'abstract','illustration'},mixed_media={'mixed_media','photomontage'}).get(requested,set())

def requested_medium(style):
    text=' '.join(map(str,style)) if isinstance(style,list) else str(style or '')
    text=''.join(c for c in unicodedata.normalize('NFD',text.casefold()) if not unicodedata.combining(c))
    if re.search(r'fotomont|photomont|collage fotograf',text):return 'photomontage'
    photo=bool(re.search(r'fotograf|photograph',text));drawing=bool(re.search(r'ilustra|illustrat|\bcomic\w*\b|caricatur|cartoon|escenas? visuales? animadas?|estilo animado',text))
    if photo and drawing:return 'mixed_media'
    if photo:return 'photograph'
    if drawing:return 'illustration'
    if re.search(r'abstract|geometric',text):return 'abstract'
    return None

def enforce_medium(prompt,style):
    medium=requested_medium(style)
    patterns=dict(photograph=r'\bphotograph(?:ic|y)?\b',photomontage=r'\bphotomontage\b',illustration=r'\billustrat\w*\b',abstract=r'\babstract\b',mixed_media=r'\bmixed.media\b')
    conflicts=dict(photograph=r'\b(?:cartoon|anime|illustrat\w*|3d render)\b',illustration=r'\b(?:photograph\w*|photorealistic|3d render)\b')
    if medium in conflicts and re.search(conflicts[medium],prompt,re.I):
        raise ValueError('El prompt cambia la tecnica solicitada ('+medium+'); describir esa tecnica sin una contradictoria.')
    original=prompt
    if medium and not re.search(patterns[medium],prompt,re.I):
        prompt=dict(photograph='Photograph, ',photomontage='Editorial photomontage, realistic photographic subject with graphic background, ',illustration='Editorial illustration, ',abstract='Abstract geometric background, ',mixed_media='Mixed media composition, ')[medium]+prompt
    style_text=' '.join(map(str,style)) if isinstance(style,list) else str(style or '')
    # La etiqueta generica seguia produciendo fotografia de producto. Dar una
    # senal visual observable sin sustituir tecnicas pictoricas explicitas.
    pictorial=r'watercolor|acuarela|oil paint|oleo|óleo|pintura|painterly|collage|3d'
    if medium=='illustration' and not re.search(pictorial,style_text,re.I) and not re.search(r'linework|hand.drawn|flat (?:color|graphic)|vector',prompt,re.I):
        prompt='Editorial illustration, drawn linework and flat graphic shapes, '+re.sub(r'^Editorial illustration,\s*','',prompt,flags=re.I)
    negative=dict(photograph='illustration, cartoon, anime, painting, 3d render',photomontage='cartoon people, anime, 3d render',illustration='photograph, photography, photo, photorealistic, realistic, product photography, 3d render',abstract='people, faces, portraits').get(medium,'')
    return prompt,dict(requested=medium,prefix_added=prompt!=original,original_prompt=original,image_style_verified=False),negative
