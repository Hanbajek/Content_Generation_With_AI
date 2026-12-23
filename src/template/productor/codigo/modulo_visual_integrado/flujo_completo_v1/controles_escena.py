"""Encuadre explícito y contradicciones textuales conocidas; no auditor de anatomía."""
import re
import unicodedata

VERSION='framing-and-text-policy-v5.1'
CONTROLS={
    'encuadre':['medium close-up','medium shot','wide shot','detail view','overhead view'],
    'escala_principal':['prominent foreground subjects','balanced subjects and setting','environment-led scene','nonfigurative composition'],
    'densidad_secundaria':['sparse secondary detail','moderate secondary detail','dense secondary detail']}


def validate_controls(direction,required=False):
    present=[key for key in CONTROLS if key in direction]
    if required or present:
        for key,allowed in CONTROLS.items():
            if direction.get(key) not in allowed:
                raise ValueError('Falta un control válido de '+key+'. Opciones: '+', '.join(allowed))
    return [(key,direction[key]) for key in CONTROLS if key in direction]


def text_conflicts(direction):
    """Detectar solicitudes positivas concretas, sin prohibir libros o pizarras vacías."""
    fields=[('elemento_dominante',direction.get('elemento_dominante','')),('entorno',direction.get('entorno',''))]
    fields += [(f'{key}[{i}]',v) for key in ('secundarios','recursos_graficos') for i,v in enumerate(direction.get(key,[]))]
    findings=[]
    for key,value in fields:
        if not isinstance(value,str):continue
        text=''.join(c for c in unicodedata.normalize('NFD',value.casefold()) if not unicodedata.combining(c))
        original=text
        surface=r'(?:white[\s_-]*boards?|chalk[\s_-]*boards?|black[\s_-]*boards?|notice[\s_-]*boards?|bill[\s_-]*boards?|bulletin[\s_-]*boards?|display[\s_-]*boards?|pizarras?|tableros? informativos?|signage|signs?(?!(?:\s+|-)language)|placards?|banners?|posters?)'
        unsafe_surface=False
        for match in re.finditer(r'\b'+surface+r'\b',original):
            before=original[max(0,match.start()-30):match.start()]
            after=original[match.end():]
            blank=bool(re.search(r'\b(?:blank|empty|unmarked|text-free|icon-only|vaci[oa]|sin escritura)\s*$',before)
                       or re.match(r'\s+(?:without (?:any )?(?:writing|text|words|equations|formulas)|with no (?:writing|text)|sin (?:texto|escritura))\b',after))
            content=re.search(r'\b(?:with|showing|displaying|containing|bearing|featuring|covered|con|mostrando)\b',after)
            if content:
                clause=after[content.start():]
                if re.fullmatch(r'(?:with|showing) (?:only )?(?:geometric (?:figures|shapes)|abstract shapes|icons|colored shapes)[ .]*',clause):
                    blank=True;content=None
                elif re.fullmatch(r'with no (?:writing|text)[ .]*',clause):content=None
            if not blank or content:
                unsafe_surface=True;break
        if unsafe_surface:
            findings.append(dict(field=key,value=value,reason='information_surface_not_explicitly_unwritten'))
            continue
        # Eliminar negaciones puntuales, no toda una cláusula: "blank board with
        # notes" sigue siendo una contradicción aunque aparezca "blank".
        nouns=r'(?:text|typography|lettering|writing|notes|words|letters|numbers|equations?|formulas?|logos?|labels?|captions?|headlines?|titles?|paragraphs?|headers?|footers?|slogans?|texto|tipografia|notas|palabras|letras|numeros|ecuaciones|rotulos|titulos|parrafos)'
        text=re.sub(r'\b(?:text|logo|lettering|label)[ -]free\b','',text)
        qualified=r'(?:(?:any|visible|legible|readable|written|printed|ningun|ninguna)\s+)*'+nouns+r'\b'
        text=re.sub(r'\b(?:no|without|sin|free of)\s+'+qualified+r'(?:\s*(?:,\s*(?:or|and)\s+|and\s+|or\s+|ni\s+|y\s+|o\s+)'+qualified+r')*','',text)
        patterns=[
            r'\b(?:clock|watch|reloj)\b.{0,45}\b\d{1,2}:\d{2}\b',
            r'\b(?:whiteboard|chalkboard|pizarra|tablero)\b.{0,45}\b(?:with|con)\s+(?:(?:a|an|una|un|scientific|mathematical|written)\s+)*(?:equations?|formulas?|ecuacion\w*|formulas)\b',
            r'\b(?:whiteboard|chalkboard|board|pizarra|tablero)\b.{0,45}\b(?:with|covered in|covered with|con)\s+(?:written\s+)?(?:notes|writing|text|words|formulas|equations|notas|texto|palabras|formulas|ecuaciones)\b',
            r'\b(?:notes|writing|text|words|formulas|equations|notas|texto|palabras|formulas|ecuaciones)\s+(?:on|across|en|sobre)\s+(?:a |the |una |la |el )?(?:whiteboard|chalkboard|board|pizarra|tablero)\b',
            r'\b(?:written|readable|legible|printed|handwritten)\s+(?:text|notes|words|letters|numbers|labels)\b',
            r'\b(?:texto|notas|palabras|letras|numeros)\s+(?:escrito\w*|legible\w*|impreso\w*)\b',
            r'\b(?:lettered|labeled|labelled)\s+(?:sign|banner|poster|diagram)\b',
            r'\b(?:sign|banner|placard|poster|board|shirt|screen|building|wall|book|letrero|cartel|pantalla|muro)\b.{0,70}\b(?:saying|reads?|bearing|spelling|que dice|con (?:la )?inscripcion)\b',
            r'\b(?:saying|reads?|bearing|spelling|displaying|showing)\s+[\x22\x27\u201c\u2018][A-Za-z0-9]',
            r'\b(?:inscription|inscribed|wordmark|wording)\b',
            # Los componentes positivos describen píxeles: una petición de texto
            # sin calificativos también contradice la base sin tipografía.
            r'\b(?:text|typography|lettering|words|letters|logos?|labels?|captions?|headlines?|titles?|paragraphs?|headers?|footers?|slogans?|texto|tipografia|palabras|letras|rotulos|titulos|parrafos)\b']
        if any(re.search(pattern,text) for pattern in patterns):
            findings.append(dict(field=key,value=value))
    return findings


def validate_text_policy(direction):
    conflicts=text_conflicts(direction)
    if conflicts:
        locations='; '.join(f'{r["field"]}={r["value"]!r}' for r in conflicts)
        raise ValueError('La base se genera sin palabras ni números, pero el plan pide contenido escrito: '+locations+'. Cambia ese componente por un recurso visual sin escritura o elimínalo. Libros y pizarras sin contenido escrito siguen permitidos. El prompt negativo no cancela una petición positiva contradictoria.')
    return dict(version=VERSION,text_conflicts=[],scope='Patrones léxicos acotados; no garantiza ausencia de pseudotexto en los píxeles.')


def validate_positive_prompt(prompt):
    """Última barrera del flujo, también tras perfiles y reanudaciones."""
    if not isinstance(prompt,str) or not prompt.strip():
        raise ValueError('Falta el prompt positivo de la escena.')
    # El compilador separa componentes con comas: la paleta y el entorno no
    # son contenido de una pizarra mencionada en un componente anterior.
    # Los campos estructurados completos ya se comprueban antes de compilar.
    return validate_text_policy(dict(secundarios=[part.strip() for part in prompt.split(',') if part.strip()]))


def unrequested_surface_conflicts(direction,brief):
    """No añadir soportes de escritura por asociación con un tema académico."""
    facts=brief.get('datos_confirmados') or {}
    request=' '.join(str(facts.get(k) or '') for k in ('solicitud_original','concepto_visual'))
    request=''.join(c for c in unicodedata.normalize('NFD',request.casefold()) if not unicodedata.combining(c))
    aliases=dict(board=r'white[\s_-]*boards?|chalk[\s_-]*boards?|black[\s_-]*boards?|notice[\s_-]*boards?|bulletin[\s_-]*boards?|pizarras?|pizarrones?|pizarron|tableros?',
                 sign=r'signage|signs?(?!(?:\s+|-)language)|letreros?|senalizacion',
                 poster=r'posters?|placards?|carteles|cartel',banner=r'banners?|pancartas?|banderolas?')
    fields=[('elemento_dominante',direction.get('elemento_dominante','')),('entorno',direction.get('entorno',''))]
    fields += [(f'{k}[{i}]',v) for k in ('secundarios','recursos_graficos') for i,v in enumerate(direction.get(k,[]))]
    conflicts=[]
    for field,value in fields:
        if not isinstance(value,str):continue
        for family,pattern in aliases.items():
            if not re.search(r'\b(?:'+pattern+r')\b',value,re.I):continue
            explicit=bool(re.search(r'\b(?:'+pattern+r')\b',request))
            denied=bool(re.search(r'\b(?:sin|no incluir|evitar|without|no)\s+(?:una?\s+|any\s+)?(?:'+pattern+r')\b',request))
            if not explicit or denied:
                conflicts.append(dict(field=field,value=value,reason='unrequested_information_surface',surface_family=family));break
    return conflicts


def validate_surface_request(direction,brief):
    conflicts=unrequested_surface_conflicts(direction,brief)
    if conflicts:
        raise ValueError('Soporte de escritura no solicitado: '+ '; '.join(r['field'] for r in conflicts)+
                         '. Elegir un recurso visual distinto, sin pizarras, carteles ni letreros; los fondos geométricos y paneles decorativos siguen permitidos.')
    return dict(version=VERSION,unrequested_surfaces=[],scope='Solo soportes introducidos en la escena; no afecta al texto ni a los paneles del compositor.')
