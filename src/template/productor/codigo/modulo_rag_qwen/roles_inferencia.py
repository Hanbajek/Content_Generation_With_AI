"""El redactor entrenado edita textos; el auditor conserva el modelo base."""
from contextlib import nullcontext


def is_editorial_revision(stage):
    if '_auditoria_' in stage:return False
    return '_revision_local' in stage or (stage.startswith('editorial_') and stage.endswith('_revision'))


def adapter_context(model, stage):
    return nullcontext() if is_editorial_revision(stage) else model.disable_adapter()


def generation_options(stage):
    return dict(prefill_chunk_size=512,cache_implementation='dynamic') if is_editorial_revision(stage) else {}


def repetitive_tail(tokens):
    """Cuatro copias consecutivas, sólo en tokens generados, nunca en el prompt."""
    return any(len(tokens)>=size*4 and all(tokens[-size:]==tokens[-size*(i+1):-size*i] for i in range(1,4))
               for size in range(4,min(256,len(tokens)//4)+1))


def loop_guard(prompt_length):
    from transformers import StoppingCriteria,StoppingCriteriaList
    class GeneratedLoop(StoppingCriteria):
        detected=False
        def __call__(self,input_ids,scores,**kwargs):
            self.detected=repetitive_tail(input_ids[0,prompt_length:].tolist())
            return self.detected
    guard=GeneratedLoop()
    return guard,StoppingCriteriaList([guard])
