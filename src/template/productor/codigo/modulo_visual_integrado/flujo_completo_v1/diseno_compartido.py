"""Contrato previo a difusión: decisiones del modelo y geometría medida compartidas."""
import copy
import hashlib
import json
import re
import sys
from common import PROJECT
sys.path.insert(0,str(PROJECT/'modulo_visual_integrado/composiciones_completas_v1'))

VERSION = 'shared-design-v3'
LAYERED_VERSION = 'shared-design-v2'
LEGACY_VERSION = 'shared-design-v1'
ROLES = ['encabezado','subencabezado','explicacion','datos','accion','creditos']
MOTIFS = ['curves','rings','dots','diagonal_shapes']


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()


def design_schema(job,brief=None):
    from plan_composicion import allocation_schema
    schema=allocation_schema(job)
    def obj(properties):
        return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
    color=dict(type='string',pattern='^#[0-9A-Fa-f]{6}$')
    schema['properties'].update(palette=obj({k:color for k in ('background','primary','secondary','accent')}),
        decorations=dict(type='array',items=dict(type='string',enum=MOTIFS),uniqueItems=True,maxItems=3),
        intensity=dict(type='string',enum=['subtle','expressive']),
        surfaces=obj({r:dict(type='string',enum=['solid','none']) for r in ROLES}))
    schema['properties'].update(
        background=obj(dict(treatment=dict(type='string',enum=['solid','linear_gradient','radial_glow']),
            direction=dict(type='string',enum=['horizontal','vertical','diagonal']),
            tint=dict(type='string',enum=['secondary','accent']),strength=dict(type='number',enum=[.08,.16,.28]))),
        ornaments=dict(type='array',maxItems=4,items=obj(dict(
            shape=dict(type='string',enum=['curves','rings','dots','diagonal_shapes','organic_blob','rays']),
            function=dict(type='string',enum=['connector','frame','accent','texture']),
            anchor=dict(type='string',enum=['title','scene','body','logistics','open_space']),
            scale=dict(type='string',enum=['small','medium','large']),
            color=dict(type='string',enum=['primary','secondary','accent']),
            opacity=dict(type='number',enum=[.08,.16,.28,.45])))),
        spatial_rhythm=dict(type='string',enum=['compact','balanced','airy']))
    schema['properties']['composition']=obj(dict(title_flow=dict(type='string',enum=['continuous','distributed']),
        body_distribution=dict(type='string',enum=['grouped','distributed']),reading_path=dict(type='string',enum=['rows','columns'])))
    from direccion_arte import schema as art_schema
    schema['properties']['art_direction']=art_schema(brief or dict(datos_confirmados=job.get('datos_confirmados',{})))
    ornament=schema['properties']['ornaments']['items']
    connector=copy.deepcopy(ornament)
    connector['properties']['shape']['enum']=['curves','diagonal_shapes']
    connector['properties']['function']['enum']=['connector']
    other=copy.deepcopy(ornament)
    other['properties']['function']['enum']=['frame','accent','texture']
    schema['properties']['ornaments']['items']={'anyOf':[connector,other]}
    for spec in schema['properties']['units']['properties'].values():
        spec['properties'].update(surface=dict(type='string',enum=['inherit','solid','none']),
            region=dict(type='string',enum=['auto','upper','lateral','lower']))
        spec['required']=list(spec['properties'])
    schema['required']=list(schema['properties'])
    locked=job.get('design_constraints',{}).get('palette')
    if locked:
        schema['properties']['palette']=obj({k:dict(type='string',enum=[locked[k]]) for k in ('background','primary','secondary','accent')})
    return schema


def design_messages(source):
    job=source['job'];brief=source['brief']
    from plan_composicion import text_units
    from estructura_referencias import model_reference
    refs=[model_reference(r)
          for r in brief.get('visual_retrieval',{}).get('references',[])[:4]]
    context=dict(request=job.get('datos_confirmados',{}).get('solicitud_original',''),
        palette_preference=brief.get('color_palette'),style=brief.get('style_keywords'),
        canvas=job['canvas'],units=text_units(job),references=refs,comparison_constraints=job.get('design_constraints',{}),
        recent_designs=source.get('design_history',[]))
    from direccion_arte import policy,INSTRUCTIONS
    from contrato_brief_visual import build_visual_intent
    context['art_direction_policy']=policy(brief)
    context['communication_intent']=build_visual_intent(brief)
    system='''Plan ONE coordinated editorial design BEFORE generating the scene. Return only the supplied JSON schema. Do not write or change any text. Current user facts and preferences have priority. References are historical design examples, never current event facts or mandatory templates.
Choose four concrete hexadecimal palette colors: background (light), primary (dark readable ink), secondary (light panel), accent (emphasis). Resolve vague instructions such as "coherent palette" into actual colors; retain explicit user colors. They are creative project colors, not certified official colors.
Background: choose solid, linear_gradient or radial_glow, its direction, tint from the palette and strength. Coordinate it with scene and panel colors, not an unrelated wallpaper.
Ornaments: choose zero to three purposeful LAYERS. Each has shape (curves, rings, dots, diagonal_shapes, organic_blob, rays), function (connector joins regions using curves or diagonal_shapes ONLY, frame accompanies an edge, accent reinforces a focal text, texture adds quiet depth), anchor (title, scene, body, logistics, open_space), scale, palette color and opacity. The renderer derives positions FROM the measured layout, never random canvas coordinates. Prefer one structural element and a subordinated detail when the request benefits from decoration; avoid filling every gap or attaching the same motif to every block. Use none for explicit no-decoration/documentary requests. decorations is a short compatibility summary using only curves/rings/dots/diagonal_shapes; actual v2 rendering uses ornaments. intensity summarizes subtle/expressive. spatial_rhythm chooses compact/balanced/airy for measured whitespace selection. These are creative proposals, not official identity rules. Do not generate institutional logos.
design_intent: image_position automatic/left/center/right; image_weight balanced/dominant. The measured engine chooses geometry BEFORE diffusion, retaining the full scene separately from text. No blank reserve for text is needed INSIDE that scene. Avoid choosing one habitual layout for all themes.
units: one entry for EVERY supplied ID, with emphasis normal/strong/lead/display, color_role encabezado/subencabezado/explicacion/datos/accion, join_previous boolean. Preserve order, keep related title words together, separate meaningful body units when useful. Never merge different functions. surfaces chooses solid colored panel or none (direct text on background) for each role. Contrast will be enforced. creditos must be solid, dependency and existing identity go lower right. rationale briefly explains hierarchy and use of references. Do not reproduce historical content.'''
    system+='''
V3 COMPOSITION: choose composition.title_flow continuous (one coherent title container, optionally wide above/below the scene) or distributed (meaningful consecutive title phrases may occupy different available regions, never cover the protected scene). body_distribution grouped joins related consecutive body units when useful; distributed keeps meaningful units independent so they can occupy different regions. Never split a sentence arbitrarily or invent content to fill space. reading_path rows/columns guides the measured search and explicit reading order; preserve each field's literal order.
Each unit also has surface inherit/solid/none and region auto/upper/lateral/lower. These are design decisions, not coordinates. Join adjacent units ONLY when their emphasis, color role, surface and region match. Keep title phrases meaningful; do not create a separate decorative box for every word. A continuous title should normally use join_previous for adjacent words with equivalent style. Per-unit surfaces allow two body blocks with different treatments. Role-level surfaces remain fallbacks. Regions are preferences subject to font fit and protection; infeasible preferences are recorded, not implemented by hiding text.
You may select up to FOUR ornament layers in this version. Use large structural forms and smaller details only when justified by request and reference descriptions. Avoid tiny disconnected scribbles and decorative filler. Whitespace metrics inspect actual text footprints, panel interiors, distances between related blocks and the institutional footer. These are operational heuristics, not mandates to fill every free area. Do not change identity clear space.'''
    system+='''
RECENT DESIGNS are summaries of automatic proposals, not templates or content sources. Consider their composition, body-block count, text surfaces and image anchor before choosing. Vary meaningful grouping or treatment when that improves THIS content, rather than changing only colors. A short coherent sentence can remain grouped; do not break titles word by word to claim variety. Independent complete body sentences may use separate regions and surfaces. Never attach ornaments to logistics or a body absent from supplied units. Explain why the chosen structure serves the actual text; repeating a structure is allowed when it fits better.'''
    system+='\nREFERENCE ROLES: style references describe graphic treatment only, not scene subjects or current facts. Use their described hierarchy, backgrounds and panels as optional principles; never import their objects, words, dates, links, colors against user preferences or institutional identifiers. A thematic reference is related to the activity but still does not confirm current facts.'
    return [dict(role='system',content=system+'\n'+INSTRUCTIONS),dict(role='user',content=json.dumps(context,ensure_ascii=False))]


def validate_design(value):
    for key in ('background','primary','secondary','accent'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',value['palette'][key]):raise ValueError('Color hexadecimal invalido: '+key)
    if any(m not in MOTIFS for m in value['decorations']) or len(set(value['decorations']))!=len(value['decorations']):
        raise ValueError('Adornos desconocidos o repetidos.')
    if value['intensity'] not in ('subtle','expressive'):raise ValueError('Intensidad desconocida.')
    if set(value['surfaces'])!=set(ROLES) or any(v not in ('solid','none') for v in value['surfaces'].values()):
        raise ValueError('Superficies incompletas.')
    if value['surfaces']['creditos']!='solid':raise ValueError('Dependencia requiere panel propio.')
    if 'background' in value:
        from fondos_editoriales import validate_layers
        validate_layers(value)
    if 'composition' in value:
        choices=dict(title_flow=('continuous','distributed'),body_distribution=('grouped','distributed'),reading_path=('rows','columns'))
        for key,allowed in choices.items():
            if value['composition'].get(key) not in allowed:raise ValueError('Composicion incompleta: '+key)
        for key,choice in value['units'].items():
            if choice.get('surface') not in ('inherit','solid','none') or choice.get('region') not in ('auto','upper','lateral','lower'):
                raise ValueError('Falta superficie o region de la unidad '+key)


def finish_design(source,value):
    from PIL import Image
    from plan_composicion import allocation_to_plan,compile_plan
    value=copy.deepcopy(value)
    original=copy.deepcopy(value.get('decorations'))
    if isinstance(original,list) and all(isinstance(m,str) and m in MOTIFS for m in original):
        value['decorations']=list(dict.fromkeys(original))
    validate_design(value)
    art_control=None
    if 'art_direction' in value:
        from direccion_arte import validate
        art_control=validate(value['art_direction'],source['brief'])
    job=copy.deepcopy(source['job'])
    settings={k:copy.deepcopy(value[k]) for k in ('palette','decorations','intensity','surfaces')}
    version=VERSION if 'composition' in value else LAYERED_VERSION if 'background' in value else LEGACY_VERSION
    if version in (VERSION,LAYERED_VERSION):settings.update({k:copy.deepcopy(value[k]) for k in ('background','ornaments','spatial_rhythm')})
    if version==VERSION:settings['composition']=copy.deepcopy(value['composition'])
    job['shared_design']=dict(version=version,**settings)
    plan=allocation_to_plan(job,value)
    # Solo dimensiones: no se analiza una imagen ficticia ni se inventan sujetos.
    with Image.new('RGB',tuple(source['scene_size'])) as size_proxy:
        layout,metrics=compile_plan(job,size_proxy,plan)
    body=job['canvas']['height']
    from componer import footer_geometry
    body-=footer_geometry(job)[0]
    area=layout['visual_area']
    aspect=(area['width']*job['canvas']['width'])/(area['height']*body)
    max_area=source['scene_size'][0]*source['scene_size'][1]
    width=max(256,round((max_area*aspect)**.5/8)*8)
    height=max(256,round((max_area/aspect)**.5/8)*8)
    # La region medida sigue siendo autoritativa; contain evita recortes al redondear a /8.
    layout['background_mode']='shared_design'
    artifact=dict(version=version,**settings,allocation=copy.deepcopy(value),layout=layout,metrics=metrics,
        generation_size=dict(width=width,height=height),scene_region=area,
        source_binding=digest(source),reference_ids=[r['id'] for r in source['brief'].get('visual_retrieval',{}).get('references',[])],
        protection='whole_scene_region',official_palette=False,
        scope='Plan de prototipo; no certifica estetica ni aprobacion institucional.')
    if original!=value.get('decorations'):
        artifact['normalization_trace']=dict(field='decorations',original=original,normalized=value['decorations'],reason='Eliminar duplicados exactos del resumen de compatibilidad; ornaments permanece intacto.')
    if art_control:
        artifact.update(art_direction=copy.deepcopy(value['art_direction']),art_direction_control=art_control)
    artifact['plan_id']=digest(artifact)
    if version in (VERSION,LAYERED_VERSION):
        from fondos_editoriales import render_layers
        with Image.new('RGB',(job['canvas']['width'],job['canvas']['height']),'white') as canvas:
            _,preflight=render_layers(canvas,body,artifact)
        artifact['background_preflight']={k:preflight[k] for k in ('opacity_factor_for_readability','direct_text_contrast_min','ornament_visibility') if k in preflight}
        artifact['plan_id']=digest({k:v for k,v in artifact.items() if k!='plan_id'})
    return artifact


def verify_artifact(artifact):
    expected=artifact['plan_id'];content={k:v for k,v in artifact.items() if k!='plan_id'}
    if digest(content)!=expected:raise ValueError('Plan compartido modificado despues de su validacion.')
    if artifact['version'] not in (VERSION,LAYERED_VERSION,LEGACY_VERSION):raise ValueError('Version de plan compartido incompatible.')


def attach_to_brief(brief,artifact):
    verify_artifact(artifact)
    result=copy.deepcopy(brief)
    result['shared_design']=artifact
    result['color_palette']=list(artifact['palette'].values())
    if artifact.get('art_direction'):
        from direccion_arte import STYLE_NAMES
        # Mantener el pedido literal en datos_confirmados; esta es una decision
        # del modelo, utilizada por compilador y perfil como tecnica acordada.
        result['previous_style_hints']=copy.deepcopy(brief.get('style_keywords',[]))
        result['style_keywords']=[STYLE_NAMES[artifact['art_direction']['medium']]]
        explicit_style=(brief.get('datos_confirmados') or {}).get('estilo_visual')
        if explicit_style:result['style_keywords'].append(explicit_style)
    return result


def scene_contract(direction):
    # El encuadre local es distinto de la posicion global del cuadro en el flyer.
    if direction.get('zona_editorial')!='no reserved zone' or direction.get('ubicacion_principal')!='centered subject':
        raise ValueError('Con plan compartido la escena ocupa su propio cuadro: usa centered subject y no reserved zone; el texto esta fuera de esa region.')


def render_background(canvas,body_height,artifact):
    """Mismos trazos raster/SVG; sin crear personas, escenas ni marcas."""
    import random
    from PIL import Image,ImageDraw
    verify_artifact(artifact)
    if artifact['version'] in (VERSION,LAYERED_VERSION):
        from fondos_editoriales import render_layers
        return render_layers(canvas,body_height,artifact)
    W=canvas.width;H=body_height;p=artifact['palette'];layer=Image.new('RGB',(W,H),p['background']);draw=ImageDraw.Draw(layer)
    svg=[f'<defs><clipPath id="limite_fondo_compartido"><rect width="{W}" height="{H}"/></clipPath></defs><g id="fondo_compartido" clip-path="url(#limite_fondo_compartido)" data-plan-id="{artifact["plan_id"]}">',f'<rect width="{W}" height="{H}" fill="{p["background"]}"/>']
    rng=random.Random(artifact['plan_id']);stroke=max(2,round(W*.006));n=5 if artifact['intensity']=='expressive' else 3
    for index,motif in enumerate(artifact['decorations']):
        color=p['accent'] if index%2==0 else p['secondary']
        for i in range(n):
            x=rng.uniform(-.1,.95)*W;y=rng.uniform(-.1,.95)*H;r=rng.uniform(.025,.12)*W
            if motif in ('rings','dots'):
                box=(x-r,y-r,x+r,y+r)
                if motif=='dots':draw.ellipse(box,fill=color)
                else:draw.ellipse(box,outline=color,width=stroke)
                svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color if motif=="dots" else "none"}" stroke="{color}" stroke-width="{0 if motif=="dots" else stroke}"/>')
            else:
                if motif=='diagonal_shapes':
                    points=[(x-r,y+r),(x+r,y-r),(x+2*r,y-r),(x,y+r)]
                    draw.polygon(points,fill=color)
                    coords=' '.join(f'{a},{b}' for a,b in points)
                    svg.append(f'<polygon points="{coords}" fill="{color}"/>')
                else:
                    controls=[(x-r,y),(x,y-2*r),(x+r,y+2*r),(x+2*r,y)]
                    points=[]
                    for step in range(49):
                        t=step/48;weights=[(1-t)**3,3*(1-t)**2*t,3*(1-t)*t*t,t**3]
                        points.append(tuple(sum(p[k]*w for p,w in zip(controls,weights)) for k in (0,1)))
                    draw.line(points,fill=color,width=stroke,joint='curve')
                    svg.append(f'<path d="M {controls[0][0]},{controls[0][1]} C '+ ' '.join(f'{a},{b}' for a,b in controls[1:])+f'" fill="none" stroke="{color}" stroke-width="{stroke}"/>')
    svg.append('</g>')
    canvas.paste(layer,(0,0))
    return ''.join(svg),dict(plan_id=artifact['plan_id'],resources=artifact['decorations'],whole_scene_protected=True,
        limitation='Escena completa sin recorte ni segmentacion; no promete fusion fotografica sin bordes.')
