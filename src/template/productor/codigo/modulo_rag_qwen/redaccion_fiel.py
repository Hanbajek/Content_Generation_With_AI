"""Audita y, si hace falta, regenera desde hechos actuales. No edita manualmente."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'modulo_visual_integrado/flujo_completo_v1'))
from common import json_object,check_content
from auditoria_editorial import make_audit_messages,finalize_audit
from lectura_auditoria import parse_audit_response
from contrato_editorial import make_messages,validate_output,validate_phase_meaning,validate_title

def repair_phase_title(data,content):
    """Si el titulo confunde lugar/etapa, usar literalmente un asunto confirmado.

    No redacta un reemplazo libre ni toca el cuerpo. La traza identifica el campo.
    """
    title=content.get('titulo')
    if data.get('sentido_fase')!='lugar' or not isinstance(title,str):return content,None
    try:validate_phase_meaning(data,title);return content,None
    except ValueError:pass
    for field in ('nombre','tema'):
        replacement=data.get(field)
        if not isinstance(replacement,str) or not replacement.strip():continue
        try:validate_title(data,replacement)
        except ValueError:continue
        return dict(content,titulo=replacement.strip()),dict(reason='fase_lugar_no_etapa',source_field=field,
            original=title,replacement=replacement.strip(),mode='copia_literal_dato_confirmado')
    return content,None

def check_schedule_coverage(data,content):
    """No aprobar un aviso de horario que omite el horario aportado en prosa.

    Fecha/hora estructuradas pueden ir en otros bloques de la composicion.
    No exige descripcion ni CTA; compara cifras solo en esta finalidad.
    """
    purpose=' '.join(str(data.get(k) or '') for k in ('tema','objetivo')).casefold()
    if not re.search(r'horarios?\b',purpose):return
    reference=' '.join(str(data.get(k) or '') for k in ('informacion_adicional','informacion_pieza','contenido_referencia'))
    shown=' '.join(str(content.get(k) or '') for k in ('titulo','subtitulo','descripcion','cta'))+' '+' '.join(str(data.get(k) or '') for k in ('fecha','hora','lugar'))
    # Ignorar ceros de minutos al aceptar 9:00 y 9 como representaciones equivalentes.
    numbers=lambda text:{int(n) for n in re.findall(r'\d+',text) if int(n)!=0}
    missing=numbers(reference)-numbers(shown)
    if missing:raise ValueError('El aviso de horario omite cifras confirmadas que no aparecen tampoco en los campos estructurados: '+', '.join(map(str,sorted(missing))))

def ensure_fidelity(data,content,generate,event=lambda message:None,prepare_candidate=None,on_rejection=None,max_candidates=3,retrieved=(),rules=''):
    """generate(messages, stage, token_limit): Qwen base, sin adaptador.

    Tres candidatos como maximo: borrador original y dos regeneraciones.
    Las respuestas de auditoria y los rechazos quedan trazados. Fallar cerrado.
    """
    if not isinstance(max_candidates,int) or isinstance(max_candidates,bool) or not 1<=max_candidates<=3:
        raise ValueError('El presupuesto debe ser de uno a tres candidatos.')
    history=[]
    seen=set()
    for candidate in range(max_candidates):
        from producto import checkpoint
        checkpoint(content,'before_editorial_revision')
        editorial_trace=None
        if prepare_candidate is not None:content,editorial_trace=prepare_candidate(content,candidate)
        content,title_repair=repair_phase_title(data,content)
        checkpoint(content,'after_editorial_revision_before_audit')
        errors=[];audit=None
        from distribucion_editorial import editorial_observations
        observations=editorial_observations(data,content)
        for observation in observations:event('Observacion editorial (no bloqueante): '+observation)
        try:
            validate_output(content);check_content(data,dict(content));check_schedule_coverage(data,content)
            from auditoria_editorial import factual_alerts
            alerts=factual_alerts(data,content)
            if alerts:raise ValueError('Afirmaciones sin respaldo: '+'; '.join(row['motivo'] for row in alerts))
        except (ValueError,TypeError,KeyError) as exc:errors.append(str(exc))
        had_content_errors=bool(errors)
        fingerprint=json.dumps(content,sort_keys=True,ensure_ascii=False)
        repeated=fingerprint in seen
        seen.add(fingerprint)
        event(f'Validación del candidato {candidate+1}/{max_candidates}.')
        # No gastar dos inferencias en auditar un borrador que ya incumple un
        # control determinista; pasar directamente a la regeneración trazada.
        for attempt in range(0 if errors else 2):
            try:
                raw=generate(make_audit_messages(data,content,error=audit_error if attempt else ''),f'fidelidad_{candidate:02d}_auditoria_{attempt+1}',1800)
                audit=finalize_audit(data,content,parse_audit_response(raw),require_claims=True);break
            except (ValueError,TypeError,KeyError) as exc:audit_error=str(exc)
        if audit is None and not errors:errors.append('Auditoria inconclusa: '+audit_error)
        elif audit is not None and not audit['valid']:
            label='Revisión editorial' if audit.get('factual_valid') and not audit.get('editorial_valid',True) else 'Auditoria factual'
            errors.append(label+': '+json.dumps(audit,ensure_ascii=False))
        history.append(dict(candidate=candidate,content=dict(content),errors=errors,audit=audit,title_repair=title_repair,editorial_revision=editorial_trace,editorial_observations=observations))
        checkpoint(content,'audited_candidate',audit)
        if not errors:
            return content,dict(status='validated_automatically',repaired=candidate>0,history=history,
                scope='Controles mecanicos y auditoria del mismo modelo base; no certifica hechos externos ni aprobacion institucional.')
        if audit is None and not had_content_errors:
            history[-1]['strategy_switch']='audit_inconclusive_no_content_rewrite'
            event('Auditoría inconclusa tras dos intentos: conservar pendiente, sin repetir el mismo prompt ni reescribir un texto sin rechazo factual.')
            break
        if on_rejection is not None:on_rejection(content,errors,candidate)
        event('Incidencia registrada en el intento: '+errors[0][:250])
        if candidate==max_candidates-1:break
        from revision_local import enabled as local_enabled,revision_spec,messages as local_messages,apply_patch as apply_local_patch
        failed_editorial=isinstance(editorial_trace,dict) and bool(editorial_trace.get('error'))
        if failed_editorial:
            history[-1]['strategy_switch']='trained_revision_failed_reconstruct_from_facts'
            event('Revision entrenada fallida: no repetirla sobre el mismo borrador; reconstruir desde hechos con el modelo base.')
        if not repeated and not failed_editorial and local_enabled(data) and isinstance(content,dict) and content.get('titulo'):
            spec=revision_spec(data,content,audit)
            if not spec['edits'] and not had_content_errors:
                event('Sin cambios textuales justificados: conservar borrador y repetir auditoría, sin reescribirlo.')
                continue
            if spec['edits']:
                event('Revisión localizada con Qwen base: '+', '.join(spec['edits']))
                try:
                    patch=json_object(generate(local_messages(data,content,spec),f'fidelidad_{candidate+1:02d}_revision_local',800))
                    revised,trace=apply_local_patch(data,content,patch,spec)
                    history[-1]['localized_revision']=trace
                    from distribucion_editorial import canonical
                    changed=any(canonical(revised.get(k))!=canonical(content.get(k)) for k in spec['edits'])
                    if changed:
                        content=revised
                        continue
                    history[-1]['strategy_switch']='localized_revision_unchanged'
                    event('La revisión devolvió el mismo contenido: cambiar a reconstrucción desde los datos confirmados.')
                except (ValueError,TypeError,KeyError) as exc:
                    history[-1]['localized_revision_error']=str(exc)
                    history[-1]['strategy_switch']='localized_revision_invalid'
                    event('La revisión localizada no produjo un cambio válido: reconstruir desde los datos confirmados.')
            event('Continuar con reconstrucción desde los hechos actuales, sin conservar el borrador como evidencia.')
        # No pasar el borrador ni sus afirmaciones erradas como referencia.
        # La retroalimentacion describe el problema sin repetir la salida.
        from corrector_actual import reconstruction_messages
        # Enviar criterios de corrección, no el borrador ni sus afirmaciones.
        if audit is not None:
            feedback=[row['motivo'] for row in audit.get('evaluaciones',[]) if row.get('estado')=='no_respaldado']
            feedback += [row.get('motivo','') for row in (audit.get('claim_review') or {}).get('evaluations',[]) if row.get('estado')=='no_respaldado']
        else:feedback=errors
        messages=reconstruction_messages(data,retrieved=retrieved,rules=rules,feedback=feedback)
        history[-1].setdefault('strategy_switch','repeated_candidate' if repeated else 'reconstruction_from_confirmed_data')
        event('Regenerando con Qwen base, sin adaptador ni ejemplos historicos.')
        try:content=json_object(generate(messages,f'fidelidad_{candidate+1:02d}_regeneracion',800))
        except (ValueError,TypeError) as exc:
            history.append(dict(stage='regeneration_parse',error=str(exc)))
            break
    options=[row for row in history if isinstance(row.get('content'),dict) and row['content'].get('titulo')]
    if options:
        def severity(row):
            audit=row.get('audit') or {}
            return (0 if audit.get('factual_valid') else 1,
                    len(audit.get('unsupported_claims',[]))+len(audit.get('missing_confirmed_data',[])),
                    len(row.get('errors',[])))
        best=min(options,key=severity)
        return best['content'],dict(status='draft_needs_review',approved=False,
            reason='Presupuesto agotado o auditoria inconclusa. Borrador disponible para el editor, no validado.',
            selection='Menos incidencias registradas; no garantiza verdad ni calidad editorial.',history=history)
    raise FidelityError('No existe un borrador interpretable; conservar trazas.',history)

class FidelityError(ValueError):
    def __init__(self,message,history):
        super().__init__(message);self.history=history
