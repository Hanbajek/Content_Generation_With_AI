"""Recuperación acotada del primer JSON; no fabrica ni completa la redacción."""
from contrato_editorial import validate_output,make_messages
from corrector_actual import reconstruction_messages
from common import json_object


def content_schema():
    # La versión instalada de LMFE entra en ForceStopParser con «¡» cuando
    # titulo usa minLength=1. La obligatoriedad/no vacío se valida después
    # con validate_output, sin restringir el español mediante la gramática.
    return dict(type='object',properties=dict(titulo=dict(type='string'),
        **{k:dict(type=['string','null']) for k in ('subtitulo','descripcion','cta')}),
        required=['titulo','subtitulo','descripcion','cta'],additionalProperties=False)


class InitialGenerationError(ValueError):
    def __init__(self,history):
        super().__init__('No se obtuvo un JSON inicial válido dentro del presupuesto de candidatos.')
        self.history=history


def obtain(data,generate,max_candidates=3,retrieved=(),rules='',feedback='',start_with_base=False,event=lambda message:None):
    """generate(messages, attempt, role) -> {raw, loop_detected}.

    Los JSON incompletos consumen candidatos del mismo presupuesto de fidelidad.
    La recuperación recibe sólo datos, estilo y motivos: nunca el texto fallido.
    """
    if not isinstance(max_candidates,int) or isinstance(max_candidates,bool) or max_candidates not in (1,2,3):raise ValueError('Presupuesto inicial entre uno y tres.')
    history=[];reasons=['El intento inicial falló por formato o repetición; generar un JSON breve y completo desde los datos confirmados.'] if start_with_base else []
    for attempt in range(max_candidates):
        role='base_recovery' if attempt or start_with_base else 'trained_writer'
        messages=reconstruction_messages(data,retrieved,rules,feedback=reasons) if role=='base_recovery' else make_messages(data,retrieved,rules,feedback)
        if role=='base_recovery':
            import json
            payload=json.loads(messages[-1]['content'])
            payload['recuperacion_formato']=dict(intento=attempt+1,fallos_anteriores=len(history),
                criterio='Entregar una sola frase de cuerpo y CTA opcional distinto. No repetir la estrategia extensa que falló.' if attempt>1 else 'Entregar uno o dos enunciados completos y cerrar el JSON.')
            messages[-1]['content']=json.dumps(payload,ensure_ascii=False)
        event(f'Generación inicial {attempt+1}/{max_candidates}: {role}.')
        generated=generate(messages,attempt,role)
        raw=generated['raw'];error=None
        try:
            if generated.get('loop_detected'):raise ValueError('Repetición en la salida inicial; no se usa el borrador incompleto.')
            content=json_object(raw);validate_output(content)
            if set(content)!=set(content_schema()['required']):raise ValueError('El JSON inicial debe contener exactamente los cuatro campos del contrato.')
        except (ValueError,TypeError,KeyError) as exc:error=str(exc)
        history.append(dict(attempt=attempt+1,role=role,errors=[error] if error else [],
            loop_detected=bool(generated.get('loop_detected')),raw_file=generated.get('raw_file')))
        if error:
            reasons=['La salida anterior fue incompleta o repetitiva. Entregar un JSON corto y completo con los cuatro campos; no repetir párrafos.']
            event('Incidencia de formato registrada; se conserva la salida y se consume un candidato.')
            continue
        return content,dict(status='valid_initial_json',history=history,invalid_candidates=attempt,
            fidelity_candidates_remaining=max_candidates-attempt)
    raise InitialGenerationError(history)
