from mensajes_redactor import model_messages,revision_runtime
from pathlib import Path
import argparse
import json
import re
import gc
import torch

from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from peft import PeftModel

from rag_utils import MODEL_NAME as EMB_MODEL_NAME, recuperar
from contrato_editorial import make_messages, validate_output, assess_title, assess_cta
from titulos_editoriales import refine_title
from cta_editorial import refine_cta
from redaccion_fiel import ensure_fidelity,FidelityError
from contexto_historico import resolve as resolve_history
from edicion_editorial import refine_editorial
from memoria_editorial import Memory, DEFAULT_DB, feedback as memory_feedback

ROOT = Path(__file__).resolve().parent

parser = argparse.ArgumentParser()
parser.add_argument("--config", default=str(ROOT / "configs" / "evento.json"))
parser.add_argument("--base-model", default="@@QWEN_MODEL@@")
parser.add_argument("--adapter", required=True)
parser.add_argument("--output", default=str(ROOT / "outputs" / "resultado_rag_qwen_lora.json"))
parser.add_argument("--top-k", type=int, default=3)
parser.add_argument("--max-new-tokens", type=int, default=800)
parser.add_argument('--index-dir',default=None)
parser.add_argument('--rules',default=None)
parser.add_argument('--feedback',default=None,help='Informe automático para corregir una generación rechazada.')
parser.add_argument('--max-candidates',type=int,choices=(1,2,3),default=3,help='Presupuesto local; el flujo completo usa uno por intento global, hasta tres en total.')
parser.add_argument('--memory-db',default=str(DEFAULT_DB),help='Base SQLite de rechazos y recomendaciones preventivas.')
parser.add_argument('--use-memory',action='store_true',help='Activar expl?citamente memoria experimental; desactivada en el flujo normal.')
parser.add_argument('--no-memory',action='store_true',help='Desactivar lectura y registro de memoria para una comparación controlada.')
parser.add_argument("--exclude-id",action="append",default=[])
parser.add_argument("--retrieval-only",action="store_true")
parser.add_argument('--proponer-lema',action='store_true',help='Proponer un lema creativo separado; no se presenta como lema oficial.')
parser.add_argument('--resume-draft',default=None,help='Revalidar un contenido_generado guardado con los mismos datos; no repetir redaccion inicial.')
parser.add_argument('--preserve-generated-copy',action='store_true',help='Auditar el borrador sin reescritura editorial cosmetica; conserva controles factuales.')
args = parser.parse_args()

CONFIG_PATH = Path(args.config)
OUTPUT_PATH = Path(args.output)
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)


with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
    datos = json.load(f)
from instrucciones_editoriales import route_instructions
datos=route_instructions(datos)

consulta_rag = (
    f"Tipo de pieza: {datos.get('tipo_pieza', '')}. "
    f"Tema: {datos.get('tema', '')}. "
    f"Público: {datos.get('publico_objetivo', '')}. "
    f"Dependencia: {datos.get('dependencia', '')}. "
    f"Información adicional: {datos.get('informacion_adicional', '')}."
    # Ampliación aditiva evaluada: no completar campos ausentes ni reemplazar
    # los datos existentes. Los ejemplos siguen siendo referencias de estilo.
    + (f" objetivo: {datos['objetivo']}." if datos.get('objetivo') else '')
    + (f" informacion_pieza: {datos['informacion_pieza']}." if datos.get('informacion_pieza') else '')
    + (f" accion_participacion: {datos['accion_participacion']}." if datos.get('accion_participacion') else '')
)

print(f"1/5 Cargando embeddings: {EMB_MODEL_NAME}")
embed_model = SentenceTransformer(EMB_MODEL_NAME,device="cpu",local_files_only=True)

print("2/5 Recuperando contexto institucional...")
resultados = recuperar(embed_model, consulta_rag, top_k=args.top_k,index_dir=args.index_dir,exclude_ids=args.exclude_id+([datos["source_id"]] if datos.get("source_id") else []))
datos=resolve_history(datos,resultados)
OUTPUT_PATH.with_suffix('.recuperacion.json').write_text(json.dumps(dict(entrada_usuario=datos,consulta_rag=consulta_rag,fuentes_recuperadas=resultados,contenido_generado={},solo_recuperacion=True),ensure_ascii=False,indent=2),encoding='utf-8')
OUTPUT_PATH.with_suffix('.contexto_historico.json').write_text(json.dumps(dict(usar_datos_historicos=datos.get('usar_datos_historicos',bool(datos.get('datos_historicos'))),datos_historicos=datos.get('datos_historicos',[]),origen=datos.get('origen_datos_historicos','usuario')),ensure_ascii=False,indent=2),encoding='utf-8')
del embed_model
gc.collect()
torch.cuda.empty_cache()

contexto = "\n\n".join(
    [
        f"[Fuente {i}] {r['titulo']} | {r['fuente']}\n{r['texto']}"
        for i, r in enumerate(resultados, start=1)
    ]
)

print("\nCONTEXTO RECUPERADO:")
print("=" * 70)
for i, r in enumerate(resultados, start=1):
    print(f"{i}. {r['titulo']} | score={r['score']:.4f}")
print("=" * 70)

reglas_actuales=Path(args.rules).read_text(encoding='utf-8') if args.rules else ''
feedback_actual=Path(args.feedback).read_text(encoding='utf-8') if args.feedback else ''
memory=Memory(args.memory_db) if args.use_memory and not args.no_memory else None
memory_trace=memory.recall(datos) if memory else dict(enabled=False,guidance=[])
OUTPUT_PATH.with_suffix('.memoria.json').write_text(json.dumps(memory_trace,ensure_ascii=False,indent=2),encoding='utf-8')
feedback_actual='\n'.join(filter(None,[feedback_actual,memory_feedback(memory_trace)]))
prompt_data=dict(datos)
if not prompt_data.get('brief_editorial',{}).get('content_contract'):
    prompt_data['brief_editorial']=dict(content_contract=dict(description_max_chars=180,subtitle_max_chars=90))
messages = make_messages(prompt_data,resultados,reglas_actuales,feedback_actual)
OUTPUT_PATH.with_suffix('.prompt.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding='utf-8')
if args.retrieval_only:
    OUTPUT_PATH.write_text(json.dumps(dict(entrada_usuario=datos,consulta_rag=consulta_rag,fuentes_recuperadas=resultados,solo_recuperacion=True),ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Recuperacion y contrato guardados: {OUTPUT_PATH}',flush=True)
    raise SystemExit(0)
if not torch.cuda.is_available():
    raise RuntimeError('Se requiere CUDA para generar con Qwen.')

from precision_inferencia import inference_dtype
compute_dtype = inference_dtype(torch)
print(f'Precision de inferencia nativa: {compute_dtype}',flush=True)

quant_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype=compute_dtype,
)

print(f"3/5 Cargando modelo base: {args.base_model}")
tokenizer = AutoTokenizer.from_pretrained(args.base_model)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

base_model = AutoModelForCausalLM.from_pretrained(
    args.base_model,
    quantization_config=quant_config,
    dtype=compute_dtype,
    device_map={"": 0},
)

print(f"4/5 Cargando adaptador LoRA: {args.adapter}")
model = PeftModel.from_pretrained(base_model, args.adapter)
model.eval()



try:
    text = tokenizer.apply_chat_template(
        model_messages(messages),
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
except TypeError:
    text = tokenizer.apply_chat_template(
        model_messages(messages),
        tokenize=False,
        add_generation_prompt=True,
    )

inputs = tokenizer(text, return_tensors="pt").to(model.device)
if inputs["input_ids"].shape[1]+args.max_new_tokens > model.config.max_position_embeddings:
    raise ValueError('El contexto excede la capacidad del modelo; reducir referencias sin truncar datos confirmados.')

print("5/5 Generando contenido institucional...")

generation_settings = dict(
    max_new_tokens=args.max_new_tokens,
    do_sample=False,
    repetition_penalty=1.1,
    # El bloqueo global incluye el prompt: impedia copiar nombres y datos
    # confirmados de ocho tokens o mas. La longitud sigue acotada arriba.
    no_repeat_ngram_size=0,
)
if args.resume_draft:
    import hashlib
    resume_path=Path(args.resume_draft)
    previous=json.loads(resume_path.read_text(encoding='utf-8'))
    # El brief incorpora controles operativos; los hechos deben coincidir.
    for key in ('tipo_pieza','tema','nombre','fecha','hora','lugar','publico_objetivo','dependencia','objetivo','accion_participacion','sentido_fase','solicitud_original','actividades','contenido_referencia','usar_datos_historicos'):
        if previous['entrada_usuario'].get(key)!=datos.get(key):raise ValueError('Cambian los datos del borrador conservado: '+key)
    raw=json.dumps(previous['contenido_generado'],ensure_ascii=False)
    OUTPUT_PATH.with_suffix('.reanudacion.json').write_text(json.dumps(dict(source=str(resume_path),
        sha256=hashlib.sha256(resume_path.read_bytes()).hexdigest(),initial_generation_reused=True,
        labels_or_copy_manually_edited=False),ensure_ascii=False,indent=2),encoding='utf-8')
    print('Revalidando borrador literal conservado; no se repite la redaccion inicial.',flush=True)
    contenido=validate_output(previous['contenido_generado'])
    initial_trace=dict(status='reused_draft',history=[],invalid_candidates=0,fidelity_candidates_remaining=args.max_candidates)
    OUTPUT_PATH.with_suffix('.raw.txt').write_text(raw,'utf-8')
else:
    from generacion_inicial import obtain,content_schema,InitialGenerationError
    from roles_inferencia import loop_guard
    import transformers.tokenization_utils as legacy_tokenization
    from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    if not hasattr(legacy_tokenization,'PreTrainedTokenizerBase'):
        legacy_tokenization.PreTrainedTokenizerBase=PreTrainedTokenizerBase
    from lmformatenforcer import JsonSchemaParser
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    from contextlib import nullcontext
    def generate_initial(messages,attempt,role):
        path=OUTPUT_PATH.with_suffix(f'.inicial_{attempt+1:02d}')
        Path(str(path)+'.messages.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),'utf-8')
        prompt=tokenizer.apply_chat_template(model_messages(messages),tokenize=False,add_generation_prompt=True,enable_thinking=False)
        initial_inputs=tokenizer(prompt,return_tensors='pt').to(model.device)
        if initial_inputs.input_ids.shape[1]+args.max_new_tokens>model.config.max_position_embeddings:
            raise ValueError('La solicitud excede el contexto; no truncar hechos.')
        guard,stops=loop_guard(initial_inputs.input_ids.shape[1])
        grammar=build_transformers_prefix_allowed_tokens_fn(tokenizer,JsonSchemaParser(content_schema()))
        gc.collect();torch.cuda.empty_cache()
        with (model.disable_adapter() if role=='base_recovery' else nullcontext()),torch.inference_mode():
            generated=model.generate(**initial_inputs,**generation_settings,stopping_criteria=stops,
                prefix_allowed_tokens_fn=grammar,prefill_chunk_size=512,cache_implementation='dynamic')
        raw=tokenizer.decode(generated[0][initial_inputs.input_ids.shape[1]:],skip_special_tokens=True).strip()
        token_ids=generated[0][initial_inputs.input_ids.shape[1]:].tolist()
        diagnostic=dict(role=role,generated_tokens=len(token_ids),last_token_ids=token_ids[-12:],
            eos_token_ids=model.generation_config.eos_token_id,loop_detected=guard.detected,
            reached_token_limit=len(token_ids)>=args.max_new_tokens)
        Path(str(path)+'.diagnostico.json').write_text(json.dumps(diagnostic,ensure_ascii=False,indent=2),'utf-8')
        raw_file=str(path)+'.raw.txt';Path(raw_file).write_text(raw,'utf-8')
        from producto import checkpoint_raw
        checkpoint_raw(raw,'initial_generation_before_validation')
        if attempt==0:OUTPUT_PATH.with_suffix('.raw.txt').write_text(raw,'utf-8')
        print('\nSALIDA INICIAL '+str(attempt+1)+' ('+role+'):\n'+raw,flush=True)
        return dict(raw=raw,loop_detected=guard.detected,raw_file=raw_file)
    try:
        external_feedback=json.loads(Path(args.feedback).read_text('utf-8')) if args.feedback else {}
    except ValueError:external_feedback={}
    try:
        contenido,initial_trace=obtain(prompt_data,generate_initial,max_candidates=args.max_candidates,
            retrieved=resultados,rules=reglas_actuales,feedback=feedback_actual,
            start_with_base=bool(external_feedback.get('initial_generation_failed')),
            event=lambda message:print(message,flush=True))
    except InitialGenerationError as exc:
        failure=dict(stage='initial_generation',error=str(exc),history=exc.history)
        OUTPUT_PATH.with_suffix('.generacion_inicial_error.json').write_text(json.dumps(failure,ensure_ascii=False,indent=2),'utf-8')
        print('Presupuesto inicial agotado; detalles conservados para el controlador.',flush=True)
        raise SystemExit(2)
OUTPUT_PATH.with_suffix('.generacion_inicial.json').write_text(json.dumps(initial_trace,ensure_ascii=False,indent=2),'utf-8')
from producto import checkpoint
checkpoint(contenido,'initial_before_title_cta_and_audit')

def generate_title(messages,attempt):
    path=OUTPUT_PATH.with_suffix(f'.titulo_{attempt:02d}')
    Path(str(path)+'.messages.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding='utf-8')
    text=tokenizer.apply_chat_template(model_messages(messages),tokenize=False,add_generation_prompt=True,enable_thinking=False)
    title_inputs=tokenizer(text,return_tensors='pt').to(model.device)
    print(f'Planificacion automatica del titulo desde datos actuales ({attempt}/2).',flush=True)
    with model.disable_adapter(),torch.inference_mode():
        generated=model.generate(**title_inputs,max_new_tokens=220,do_sample=False,repetition_penalty=1.0,no_repeat_ngram_size=0)
    title_raw=tokenizer.decode(generated[0][title_inputs.input_ids.shape[1]:],skip_special_tokens=True).strip()
    Path(str(path)+'.raw.txt').write_text(title_raw,encoding='utf-8')
    return title_raw

try:
    contenido,title_trace=refine_title(prompt_data,contenido,generate_title)
except ValueError as exc:
    if memory:memory.record(datos,contenido,['Titulo: '+str(exc)],OUTPUT_PATH,candidate='title')
    OUTPUT_PATH.with_suffix('.titulo_error.json').write_text(json.dumps(dict(stage='planificacion_titulo',error=str(exc)),ensure_ascii=False,indent=2),encoding='utf-8')
    raise
OUTPUT_PATH.with_suffix('.titulo_traza.json').write_text(json.dumps(title_trace,ensure_ascii=False,indent=2),encoding='utf-8')

def generate_cta(messages,attempt):
    path=OUTPUT_PATH.with_suffix(f'.cta_{attempt:02d}')
    Path(str(path)+'.messages.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding='utf-8')
    text=tokenizer.apply_chat_template(model_messages(messages),tokenize=False,add_generation_prompt=True,enable_thinking=False)
    cta_inputs=tokenizer(text,return_tensors='pt').to(model.device)
    print('Revision opcional del CTA desde datos actuales.',flush=True)
    with model.disable_adapter(),torch.inference_mode():
        generated=model.generate(**cta_inputs,max_new_tokens=180,do_sample=False,repetition_penalty=1.0,no_repeat_ngram_size=0)
    cta_raw=tokenizer.decode(generated[0][cta_inputs.input_ids.shape[1]:],skip_special_tokens=True).strip()
    Path(str(path)+'.raw.txt').write_text(cta_raw,encoding='utf-8')
    return cta_raw

contenido,cta_trace=refine_cta(prompt_data,contenido,generate_cta)
OUTPUT_PATH.with_suffix('.cta_traza.json').write_text(json.dumps(cta_trace,ensure_ascii=False,indent=2),encoding='utf-8')

def generate_fidelity(messages,stage,limit):
    # Las auditorías siguen recibiendo únicamente su contrato independiente.
    # La orientación experimental acompaña también las revisiones localizadas.
    if '_revision_local' in stage or (stage.startswith('editorial_') and stage.endswith('_revision')):
        from orientacion_editorial import local_revision_context
        messages=local_revision_context(prompt_data,messages,resultados,reglas_actuales)
    # Auditorías conservan su contrato; solo la generación/revisión recibe pautas.
    if memory and '_auditoria_' not in stage:
        prevention=memory_feedback(memory.recall(datos))
        if prevention:messages=[dict(role='system',content=prevention),*messages]
    path=OUTPUT_PATH.with_suffix('.'+stage)
    Path(str(path)+'.messages.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding='utf-8')
    text=tokenizer.apply_chat_template(model_messages(messages),tokenize=False,add_generation_prompt=True,enable_thinking=False)
    stage_inputs=tokenizer(text,return_tensors='pt').to(model.device)
    print('Control de fidelidad: '+stage,flush=True)
    grammar={}
    from roles_inferencia import is_editorial_revision,adapter_context,generation_options
    is_revision=is_editorial_revision(stage)
    runtime=revision_runtime(messages) if is_revision else {}
    development_revision=is_revision and bool(runtime.get('development'))
    if '_auditoria_' in stage or is_revision:
        # El auditor interno usa el mismo contrato tipado que el independiente.
        # Restringe formato/IDs, sin imponer el resultado de la evaluación.
        import transformers.tokenization_utils as legacy_tokenization
        from transformers.tokenization_utils_base import PreTrainedTokenizerBase
        if not hasattr(legacy_tokenization,'PreTrainedTokenizerBase'):
            legacy_tokenization.PreTrainedTokenizerBase=PreTrainedTokenizerBase
        from lmformatenforcer import JsonSchemaParser
        from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
        from auditoria_editorial import audit_schema
        if is_revision:
            from revision_local import revision_schema,proposal_schema
            payload=json.loads(messages[-1]['content'])
            revision_contract=dict(edits=runtime['edits'],sparse_topic=runtime.get('sparse_topic',False))
            schema=proposal_schema(revision_contract,prompt_data) if revision_contract['sparse_topic'] else revision_schema(revision_contract)
            Path(str(path)+'.schema.json').write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding='utf-8')
        else:
            audited_content=json.loads(messages[-1]['content'])['texto_generado']
            schema=audit_schema(prompt_data,audited_content)
        global _enforcer_tokenizer_data
        from lmformatenforcer.integrations.transformers import build_token_enforcer_tokenizer_data
        if '_enforcer_tokenizer_data' not in globals():
            _enforcer_tokenizer_data=build_token_enforcer_tokenizer_data(tokenizer)
        fn=build_transformers_prefix_allowed_tokens_fn(_enforcer_tokenizer_data,JsonSchemaParser(schema))
        if '_auditoria_' in stage:
            from filtro_ascii import allowed_ascii_tokens,filter_allowed
            whitelist=allowed_ascii_tokens(_enforcer_tokenizer_data)
            grammar=dict(prefix_allowed_tokens_fn=lambda batch,ids:filter_allowed(fn(batch,ids),whitelist))
        else:
            grammar=dict(prefix_allowed_tokens_fn=fn)
    print('Rol de inferencia: '+('redactor entrenado con adaptador' if is_revision and not development_revision else 'modelo base sin adaptador'),flush=True)
    from roles_inferencia import loop_guard
    guard,stops=loop_guard(stage_inputs.input_ids.shape[1])
    # El adaptador ya produjo un cuerpo ausente/nominal: desarrollar desde tema
    # usa el corrector base existente, no repite el patrón que acaba de fallar.
    gc.collect()
    torch.cuda.empty_cache()
    numeric_options={}
    if is_revision:
        from restricciones_numericas import grounded_revision_options
        numeric_options,numeric_trace=grounded_revision_options(tokenizer,prompt_data)
        Path(str(path)+'.generation_grounding.json').write_text(json.dumps(numeric_trace,ensure_ascii=False,indent=2),encoding='utf-8')
    with (model.disable_adapter() if development_revision else adapter_context(model,stage)),torch.inference_mode():
        generated=model.generate(**stage_inputs,max_new_tokens=limit,do_sample=False,repetition_penalty=1.05 if development_revision else 1.0,no_repeat_ngram_size=0,stopping_criteria=stops,**generation_options(stage),**grammar,**numeric_options)
    stage_raw=tokenizer.decode(generated[0][stage_inputs.input_ids.shape[1]:],skip_special_tokens=True).strip()
    Path(str(path)+'.raw.txt').write_text(stage_raw,encoding='utf-8')
    if guard.detected:raise ValueError('Bucle de repeticion en tokens generados; salida conservada, no aplicable como revision.')
    return stage_raw

def prepare_editorial_candidate(content,candidate):
    from distribucion_editorial import editorial_observations,distribution_issues
    observations=editorial_observations(prompt_data,content)
    if args.preserve_generated_copy:
        return dict(content),dict(used=False,policy='preserve_generated_copy',observed_distribution=observations)
    from calidad_redaccion import deduplicate_optional
    content,dedup_trace=deduplicate_optional(prompt_data,content)
    observations=editorial_observations(prompt_data,content)
    issues=observations
    if not issues:
        return dict(content),dict(used=bool(dedup_trace['changes']),policy='editorial_bounded_v2',observed_distribution=observations,normalizacion_copia_generada=dedup_trace)
    # Una revision localizada por candidato, solo ante repeticion comprobada.
    # No recorta el texto por reglas ni transforma preferencias en rechazos.
    from revision_local import revision_spec,messages,apply_patch as apply_revision
    from common import json_object
    spec=revision_spec(prompt_data,content)
    if not spec['edits']:
        return dict(content),dict(used=False,policy='editorial_bounded_v3',observed_distribution=observations)
    try:
        patch=json_object(generate_fidelity(messages(prompt_data,content,spec),f'editorial_{candidate:02d}_revision',900))
        revised,trace=apply_revision(prompt_data,content,patch,spec)
        from contrato_editorial import validate_title
        validate_title(prompt_data,revised['titulo'])
        trace.update(used=True,correction_applied=bool(trace['changed_fields']),
                     normalizacion_copia_generada=dedup_trace,
                     editorial_status='pending' if editorial_observations(prompt_data,revised) else 'bounded_checks_passed',
                     pending_observations=editorial_observations(prompt_data,revised),
                     policy='editorial_bounded_v3',observed_distribution=observations,
                     unresolved_distribution=distribution_issues(prompt_data,revised))
        return revised,trace
    except (ValueError,TypeError,KeyError) as exc:
        return dict(content),dict(used=False,policy='editorial_bounded_v2',error=str(exc),
                                 observed_distribution=observations,unresolved_distribution=issues)

try:
    contenido,fidelity_trace=ensure_fidelity(prompt_data,contenido,generate_fidelity,lambda message:print(message,flush=True),
        prepare_candidate=prepare_editorial_candidate,
        on_rejection=(lambda content,errors,candidate:memory.record(datos,content,errors,OUTPUT_PATH,candidate)) if memory else None,
        max_candidates=initial_trace['fidelity_candidates_remaining'],retrieved=resultados,rules=reglas_actuales)
except FidelityError as exc:
    OUTPUT_PATH.with_suffix('.fidelidad_error.json').write_text(json.dumps(dict(stage='fidelidad',error=str(exc),history=exc.history),ensure_ascii=False,indent=2),encoding='utf-8')
    print('Intento sin salida validada; detalles conservados para el controlador.',flush=True)
    raise SystemExit(2)
from politica_textual import audit_binding
fidelity_trace['audit_binding']=audit_binding(datos,contenido)
OUTPUT_PATH.with_suffix('.fidelidad_traza.json').write_text(json.dumps(fidelity_trace,ensure_ascii=False,indent=2),encoding='utf-8')
if memory:memory.record(datos,contenido,[],OUTPUT_PATH,event='internal_validation_passed')

if args.proponer_lema:
    lema_messages=[dict(role='system',content='''Propón un lema breve para acompañar una pieza universitaria. Devuelve SOLO JSON con lema: texto o null. Puede ser una frase breve o un hashtag legible que invite a compartir o exprese pertenencia. Es una propuesta creativa, no una campaña ni un lema oficial de la Universidad. No copies el título ni el CTA, no inventes premios, disciplinas, requisitos, canales, fechas ni hechos del evento. Usa los datos solo para orientar la propuesta. No escribas los nombres técnicos de los campos.'''),
        dict(role='user',content=json.dumps(dict(asunto=datos.get('tema'),publico=datos.get('publico_objetivo'),contenido=contenido),ensure_ascii=False))]
    lema_raw=generate_fidelity(lema_messages,'lema_propuesto',180)
    lema_value=json.loads(lema_raw).get('lema')
    if lema_value is not None and (not isinstance(lema_value,str) or not lema_value.strip()):
        raise ValueError('El lema propuesto debe ser texto no vacio o null.')
    contenido['lema']=lema_value
    OUTPUT_PATH.with_suffix('.lema_traza.json').write_text(json.dumps(dict(propuesto=True,oficial=False,
        modelo='Qwen3 base, sin adaptador; propuesta posterior a fidelidad de los cuatro campos',
        requiere_auditoria_conjunto=True,lema=lema_value),ensure_ascii=False,indent=2),encoding='utf-8')

for campo in ["titulo", "subtitulo", "descripcion", "cta"]:
    if campo not in contenido:
        contenido[campo] = None

resultado = {
    "generacion_inicial": initial_trace,
    "estado": "borrador_pendiente_validacion_factual_y_editorial",
    "entrada_usuario": datos,
    "consulta_rag": consulta_rag,
    "fuentes_recuperadas": [
        {
            "id": r.get("id"),
            "titulo": r.get("titulo"),
            "fuente": r.get("fuente"),
            "score": r.get("score"),
            "texto": r.get("texto"),
            "tipo": r.get("tipo"),
            "trace": r.get("trace"),
        }
        for r in resultados
    ],
    "modelo_textual": {
        "base_model": args.base_model,
        "adapter": str(Path(args.adapter)),
        "compute_dtype": str(compute_dtype),
        "modo": "Qwen3 + QLoRA + RAG",
        "generacion": generation_settings,
        "preserve_generated_copy": args.preserve_generated_copy,
    },
    "contenido_generado": contenido
}
resultado['control_titulo']=assess_title(prompt_data,contenido['titulo'])
resultado['planificacion_titulo']=title_trace
resultado['observaciones_cta']=assess_cta(prompt_data,contenido)
resultado['planificacion_cta']=cta_trace
resultado['control_fidelidad']=fidelity_trace
resultado['memoria_editorial']=memory_trace
resultado['planificacion_titulo']['scope']='Traza previa al control de fidelidad; si hubo regeneracion, consultar control_titulo para el encabezado final.'
resultado['planificacion_cta']['scope']='Traza previa al control de fidelidad; si hubo regeneracion, consultar observaciones_cta para el CTA final.'

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    json.dump(resultado, f, ensure_ascii=False, indent=2)

print("\nCONTENIDO GENERADO:")
print(json.dumps(contenido, ensure_ascii=False, indent=2))
print("\nArchivo compatible con el módulo visual:")
print(OUTPUT_PATH)
