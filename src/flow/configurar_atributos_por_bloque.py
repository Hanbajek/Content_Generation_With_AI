"""Reusable v2: Qwen chooses effects, surfaces, shapes and tints per block."""
import argparse, contextlib, hashlib, importlib.util, io, json, shutil, subprocess, sys
from pathlib import Path

FEATURES=['word','glyph','scale','shadow','outline','double','gradient','italic','tracking','arc','tilt','stagger','underline']
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def configure(out,start=False):
    selfcopy=out/'configurar_atributos_por_bloque.py'
    if Path(__file__).resolve()!=selfcopy.resolve():shutil.copy2(__file__,selfcopy)
    runner=out/'runner.py';text=runner.read_text('utf-8')
    marker="                stage(folder,'06_planificador'"
    text=text.replace(marker,"                stage(folder,'05c_atributos_por_bloque',VPY,out/'configurar_atributos_por_bloque.py',['prepare',out,folder],120)\n"+marker,1)
    text=text.replace('Prueba de tipografía recuperada','Tipografía automática por bloque');runner.write_text(text,'utf-8')
    p=out/'integrar_flujo_tipografico_v1.py';text=p.read_text('utf-8')
    text=text.replace("model_styles_from_proposals=[p.get('_style_id') for p in read(root/'pieza/proposals.json')['proposals']]", "model_typography_by_block=[{k:v['typography'] for k,v in p.items() if isinstance(v,dict) and 'typography' in v} for p in read(root/'pieza/proposals.json')['proposals']],style_selection='model_per_block'")
    text=text.replace("style=decisions.get('plan_id'),png_sha256", "style=decisions.get('plan_id'),block_decisions=decisions.get('decisions',[]),png_sha256")
    text=text.replace("        cards.append(f'<article>","        style_details='<p>'+html.escape('; '.join(d['field']+': '+', '.join(d['features'])+' / '+d['effective_surface']+' / '+d['shape'] for d in decisions.get('decisions',[])))+'</p>'\n        cards.append(f'<article>")
    text=text.replace("<img src=\"{png.name}\"><p>","<img src=\"{png.name}\">{style_details}<p>")
    text=text.replace('Plan tipográfico elegido por Qwen junto con la geometría;', 'Atributos, paneles, formas y tintas elegidos por Qwen para cada bloque;')
    compile(text,str(p),'exec');p.write_text(text,'utf-8')
    shutil.copy2(Path(__file__).parent/'diversidad_propuestas.py',out/'diversidad_propuestas.py')
    selected=read(out/'seleccion.json');selected[0]['topic']='taller de mapas estelares — atributos automáticos';save(out/'seleccion.json',selected)
    save(out/'configuracion_atributos.json',dict(selection='model_per_block',features=FEATURES,surfaces=['auto','none','full','lines'],shapes=['rectangle','rounded','organic','pill','ribbon','torn','brush'],tints=['image','dark','light','accent'],max_effects_per_block=8,manual_style_presets=False,all_55_catalogue_dimensions_implemented=False))
    protocol=read(out/'protocolo.json');protocol.update(style_selected_by='Qwen per-block typography JSON in the geometry generation',manual_style_presets=False)
    for name in list(protocol['files_sha256']):protocol['files_sha256'][name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    for name in ('configurar_atributos_por_bloque.py','configuracion_atributos.json','diversidad_propuestas.py'):protocol['files_sha256'][name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    save(out/'protocolo.json',protocol)
    (out/'README.md').write_text('''# Flujo automático por bloque — versión 2

El usuario aporta el contenido del pedido; no necesita describir la tipografía. Qwen genera geometría y, para cada bloque existente, elige una lista de cero a ocho efectos entre los trece implementados, la presencia de soporte, la forma del panel y una familia de tinta. No elige entre tres combinaciones fijadas por el supervisor ni entre veinte recetas. El vocabulario admite combinaciones abiertas dentro de las capacidades del renderer.

Los trece recursos son color por palabra, color por letra, escala, sombra, contorno, doble contorno, degradado, cursiva, espaciado, arco suave, inclinación, escalonado y subrayado. Las superficies pueden ser libres, panel completo, franjas por línea o decisión de contraste. Las tintas se derivan de los colores de la imagen. No se afirma que los 55 atributos observados estén todos implementados: lettering libre, brillos metálicos, adornos dentro de glifos y oclusiones complejas siguen fuera de este renderer.

El modelo decide; las comprobaciones posteriores pueden restaurar un panel, ajustar el color o reducir un efecto si no cabe. Se registran la propuesta original y la decisión efectiva. No se cambia la redacción para hacer caber un adorno. Fondo y pie institucional siguen siendo raster; textos y paneles son SVG editables.

Esta es una copia aislada; no sustituye la interfaz ni los pesos originales. Se ejecutan nuevamente interpretación, redacción RAG, imagen PixArt, recuperación y planificación. El redactor conserva su recuperación acotada cuando todos sus intentos previos fallan. Los resultados quedan pendientes de revisión estética.

Para crear otra ejecución: `python configurar_atributos_por_bloque.py create --prompt-file pedido.txt --start`. Cada pedido crea otra carpeta con su código, entrada, parámetros y registros. No se entrena ni instala paquetes.
''','utf-8')
    print(out,flush=True)
    if start:subprocess.Popen(['powershell.exe','-NoExit','-ExecutionPolicy','Bypass','-File',str(out/'ver_proceso.ps1')],creationflags=subprocess.CREATE_NEW_CONSOLE)

def prepare(out,folder):
    shutil.copy2(Path(__file__).parent/'diversidad_propuestas.py',folder/'layout/code/diversidad_propuestas.py')
    target=folder/'layout';payload=read(target/'typography_plans.json');payload['selection']='model_per_block';payload['legacy_plans_not_used']=payload['plans'];payload['plans']=[];payload['vocabulary']=read(out/'configuracion_atributos.json');save(target/'typography_plans.json',payload)
    attribute_map=dict(word='word_color_emphasis',glyph='per_glyph_color',scale='mixed_scale',shadow='offset_shadow',outline='contrasting_outline',double='layered_outline',gradient='gradient_fill',italic='italic_visual',tracking='tracking_wide',arc='arc_path',tilt='rotated_block',stagger='staggered_lines',underline='underline')
    wanted=set(attribute_map.values())|{'organic_panel','rounded_panel','ribbon_panel','capsule_panel','torn_panel','brush_panel','free_text_on_image'}
    candidates=[]
    for row in read(out/'typography_library/catalogo_atributos.json'):
        attrs=[dict(role=o['role'],attribute=o['attribute']) for o in row['visual_attributes'] if o['attribute'] in wanted]
        if attrs:candidates.append(dict(id=row['id'],image=row['image'],image_sha256=row['image_sha256'],attributes=attrs))
    references=[];covered=set()
    while candidates and len(references)<8:
        best=max(candidates,key=lambda r:len({a['attribute'] for a in r['attributes']}-covered))
        fresh={a['attribute'] for a in best['attributes']}-covered
        if not fresh:break
        references.append(best);covered.update(fresh);candidates=[r for r in candidates if r['image_sha256']!=best['image_sha256']]
    payload['references']=references;payload['requested_attributes_without_observed_evidence']=sorted(wanted-covered);save(target/'typography_plans.json',payload)
    save(target/'renderer_capabilities.json',dict(version='per-block-v2',features_to_attributes=attribute_map,implemented_features=FEATURES,observed_evidence_missing=sorted(wanted-covered),original_catalogue_support_labels_unchanged=True,scope='Current renderer capabilities; not exhaustive catalogue implementation'))
    p=target/'code/experiment.py';text=p.read_text('utf-8')
    start=text.index('        # AUTOMATIC_TYPOGRAPHY_SCHEMA');end=text.index('        from compact_context import compact',start)
    code="""        # AUTOMATIC_ATTRIBUTES_PER_BLOCK_V2
        typography=read(out/'typography_plans.json')
        attribute_schema=dict(type='object',properties=dict(
            features=dict(type='array',items=dict(type='string',enum=FEATURE_VOCAB),minItems=0,maxItems=8),
            surface=dict(type='string',enum=['auto','none','full','lines']),
            shape=dict(type='string',enum=['rectangle','rounded','organic','pill','ribbon','torn','brush']),
            tint=dict(type='string',enum=['image','dark','light','accent'])),
            required=['features','surface','shape','tint'],additionalProperties=False)
        for item in data['blocks']:
            props[item['id']]['properties']['typography']=copy.deepcopy(attribute_schema)
            props[item['id']]['required'].append('typography')
""".replace('FEATURE_VOCAB',repr(FEATURES))
    text=text[:start]+code+text[end:]
    start=text.index("        messages[0]['content']+=' Also select _style_id");end=text.index("        save(folder/'messages.json'",start)
    addition="""        messages[0]['content']+=' For EVERY existing block return typography with features, surface, shape, tint. Select zero to eight compatible effects; plain text is valid. Do not assign every effect everywhere. Titles can be expressive; descriptions usually need few or no effects. word and glyph are alternative color patterns, gradient replaces them; double already includes outline. Free text, full panels and per-line strips are all valid for any role. tint selects colors derived from this image: image, dark, light or complementary accent. Keep readability and footer identity. Offer one restrained, one expressive and one balanced interpretation. The expressive alternative should use two to four compatible title effects when legible; other roles may have zero effects. Do not make all alternatives plain or all overloaded. Never rewrite public text.'
        context=json.loads(messages[1]['content'])
        context['typographic_features']=dict(word='alternating word color',glyph='alternating glyph color',scale='mixed word scale',shadow='offset shadow',outline='contrasting outline',double='two outlines',gradient='vertical color gradient',italic='Ancizar italic',tracking='wider letter spacing',arc='gentle curved baseline',tilt='slightly rotated line',stagger='offset alternate lines',underline='short underline')
        messages[0]['content']+=' Make the three proposals visibly different in composition, supporting-text size, color treatment and surfaces, not tiny shifts. Include one description without a filled panel, one with partial line support, and one with a discreet organic support when contrast allows. Keep related blocks grouped and preserve the title font size across alternatives. Vary compatible effects using the reference vocabulary; never overload body text.'
        context['surface_choices']=dict(auto='choose by measured contrast',none='no filled support',full='one panel for block',lines='strip behind each line')
        context['typographic_references']=[dict(id=r['id'],attributes=[[a['role'],a['attribute']] for a in r['attributes'][:6]]) for r in typography['references'][:8]]
        for ref in context.get('retrieved_examples',[]):
            if 'layout_description' in ref:ref['layout_description']=ref['layout_description'][:160]
        messages[1]['content']=json.dumps(context,ensure_ascii=False,separators=(',',':'))
"""
    text=text[:start]+addition+text[end:];text=text.replace('max_new_tokens=2300','max_new_tokens=3000')
    compile(text,str(p),'exec');p.write_text(text,'utf-8')
    text=p.read_text('utf-8')
    from diversidad_propuestas import patch_render_audit
    text=patch_render_audit(text)
    text += "\nfrom diversidad_propuestas import install as install_diversity\ninstall_diversity()\n" if "if __name__" not in text else ''
    marker="if __name__=='__main__':"
    if marker in text:
        text=text.replace(marker,"from diversidad_propuestas import install as install_diversity\ninstall_diversity()\n\n"+marker,1)
    compile(text,str(p),'exec');p.write_text(text,'utf-8')
    print('Automático por bloque: 13 efectos combinables, superficies, formas y tintas; sin recetas manuales.',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['configure','prepare','create']);parser.add_argument('out',type=Path,nargs='?');parser.add_argument('folder',type=Path,nargs='?');parser.add_argument('--prompt-file',type=Path);parser.add_argument('--start',action='store_true');args=parser.parse_args()
    if args.mode=='prepare':prepare(args.out,args.folder)
    elif args.mode=='configure':configure(args.out,args.start)
    else:
        if not args.prompt_file:parser.error('--prompt-file es obligatorio')
        source=Path(__file__).parent/'integrar_flujo_tipografico_v1.py';spec=importlib.util.spec_from_file_location('flow_builder',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):m.setup(args.prompt_file.read_text('utf-8-sig'),False)
        configure(Path(buf.getvalue().strip().splitlines()[-1]),args.start)
