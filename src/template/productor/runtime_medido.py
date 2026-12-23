"""Mide llamadas nativas; no cambia sus prompts, limites ni decisiones."""
import json,runpy,sys,time
from pathlib import Path
import torch
from transformers.generation.utils import GenerationMixin
script=Path(sys.argv[1]);sys.argv=sys.argv[1:];sys.path.insert(0,str(script.parent))
path=Path(sys.argv[sys.argv.index('--output')+1]).with_suffix('.runtime.json')
original=GenerationMixin.generate;records=[]
def measured(self,*args,**kwargs):
    kwargs.setdefault('prefill_chunk_size',512);kwargs.setdefault('cache_implementation','dynamic')
    callback=kwargs.get('prefix_allowed_tokens_fn');grammar=dict(seconds=0.0,calls=0)
    if callback:
        def wrapped(*a,**kw):
            begin=time.perf_counter()
            try:return callback(*a,**kw)
            finally:grammar['seconds']+=time.perf_counter()-begin;grammar['calls']+=1
        kwargs['prefix_allowed_tokens_fn']=wrapped
    row=dict(input_tokens=int(kwargs['input_ids'].shape[-1]),max_new_tokens=kwargs.get('max_new_tokens'),grammar=grammar)
    start=time.perf_counter()
    try:
        result=original(self,*args,**kwargs)
        row['generated_tokens']=int(result.shape[-1])-row['input_tokens'];return result
    except Exception as exc:row['error']=str(exc);raise
    finally:
        if torch.cuda.is_available():torch.cuda.synchronize()
        row['seconds']=time.perf_counter()-start;records.append(row)
        path.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
GenerationMixin.generate=measured
runpy.run_path(str(script),run_name='__main__')
