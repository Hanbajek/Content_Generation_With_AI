"""Presupuesto único de intentos y reutilización exacta de auditorías válidas."""
import copy
import hashlib
import json
from pathlib import Path

MAX_TEXT_ATTEMPTS=3
VERSION='text-policy-v2-structured-feedback'


def failure_feedback(failure):
    """Motivos concretos del ultimo candidato; no convertir su texto en hechos."""
    history=failure.get('history') or []
    last=history[-1] if history else {}
    errors=last.get('errors') or [failure.get('error') or 'Borrador sin validacion.']
    audit=copy.deepcopy(last.get('audit') or {})
    if audit:
        reasons=[r.get('motivo','') for r in audit.get('evaluaciones',[]) if r.get('estado')=='no_respaldado']
        reasons+=[r.get('motivo','') for r in (audit.get('claim_review') or {}).get('evaluations',[]) if r.get('estado')=='no_respaldado']
        reasons+=audit.get('purpose_issues',[])+audit.get('editorial_issues',[])
        if reasons:errors=list(dict.fromkeys(reason for reason in reasons if reason))
    # Los campos rechazados orientan revision_spec. No son hechos actuales:
    # conservar su origen y no convertir el mensaje completo en datos fuente.
    structured={key:audit[key] for key in ('evaluaciones','claim_review','editorial_issues','purpose_issues','missing_purpose','factual_valid','editorial_valid','deterministic_alerts') if key in audit}
    return dict(**structured,valid=False,unsupported_claims=audit.get('unsupported_claims',[]),reason='; '.join(map(str,errors)),
                initial_generation_failed=failure.get('stage')=='initial_generation',
                validation_errors=errors,missing_confirmed_data=audit.get('missing_confirmed_data',[]),
                feedback_provenance='Ultimo candidato rechazado; orienta correcciones, nunca confirma hechos.')


def normalized_copy(content):
    return {key:(content.get(key) or '').strip() for key in ('titulo','subtitulo','descripcion','cta','lema')}


def audit_binding(data,content):
    here=Path(__file__).resolve().parent
    project=here.parents[1]
    paths=[here/'common.py',here/'auditoria_editorial.py',here/'afirmaciones_textuales.py',here/'lectura_auditoria.py',here/'logistica_textual.py',
           project/'modulo_rag_qwen/cobertura_contenido.py',project/'modulo_rag_qwen/contrato_editorial.py',
           project/'modulo_rag_qwen/contexto_historico.py',project/'modulo_rag_qwen/desarrollo_editorial.py',here/'creatividad_textual.py',project/'modulo_rag_qwen/calidad_redaccion.py',project/'modulo_rag_qwen/instrucciones_editoriales.py']
    paths.extend([project/'modulo_rag_qwen/contexto_institucional.py',project/'modulo_rag_qwen/contexto_institucional.json'])
    paths.append(project/'modulo_rag_qwen/contexto_siglas.py')
    paths.append(project/'modulo_rag_qwen/proposito_textual.py')
    paths.extend(project/'modulo_rag_qwen'/name for name in ('distribucion_editorial.py','revision_local.py','orientacion_editorial.py','desarrollo_no_redundante.py','mensajes_redactor.py'))
    paths.append(project/'modulo_rag_qwen/restricciones_numericas.py')
    from common import comparable_input
    evidence_files={}
    if data.get('rag_index_dir'):
        path=Path(data['rag_index_dir'])/'documentos_indexados.json'
        evidence_files[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    payload=dict(data=comparable_input(data),content=normalized_copy(content),evidence_files=evidence_files,
                 validators={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in paths})
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
    return dict(version=VERSION,sha256=digest)


def reusable_audit(data,result):
    trace=result.get('control_fidelidad') or {}
    if trace.get('status')!='validated_automatically':return None
    content=result.get('contenido_generado') or {}
    if trace.get('audit_binding')!=audit_binding(data,content):return None
    history=trace.get('history') or []
    if not history:return None
    final=history[-1]
    if final.get('errors') or normalized_copy(final.get('content') or {})!=normalized_copy(content):return None
    audit=final.get('audit') or {}
    if audit.get('valid') is not True or audit.get('audit_version') not in ('catalogo-evidencia-v5-unidades','catalogo-evidencia-v6-encabezado-literal','catalogo-evidencia-v7-editorial','catalogo-evidencia-v8-identidad','catalogo-evidencia-v9-proposito','catalogo-evidencia-v10-redaccion'):return None
    if (audit.get('claim_review') or {}).get('complete') is not True:return None
    return copy.deepcopy(audit)
