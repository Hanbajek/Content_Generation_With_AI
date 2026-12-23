"""Check real paths, resource integrity, syntax and installed versions; no model run."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from project_paths import ROOT,settings,read,runtime_dir,resources_dir

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify-resources',action='store_true');args=p.parse_args()
    cfg=settings();checks=[]
    required=[cfg[k] for k in ('text_python','visual_python')]
    required += [cfg['tokens'][key]/'config.json' for key in ('QWEN_MODEL','BGE_MODEL')]
    required += [cfg['pixart_model']/'model_index.json',cfg['pixart_adapter']/'adapter_model.safetensors',resources_dir()/'text_adapter/adapter_model.safetensors',resources_dir()/'text_index/bge_m3_embeddings.npy',resources_dir()/'layout_library/biblioteca_relacional.json',resources_dir()/'institutional/fonts/AncizarSans-Variable.ttf',runtime_dir()/'app/template/productor/codigo/modulo_rag_qwen/contexto_institucional.json']
    for path in required:
        checks.append(dict(check='path',path=str(path),ok=path.exists()))
    for p in (runtime_dir()/'app').rglob('*.py'):
        try:compile(p.read_text('utf-8-sig'),str(p),'exec');ok=True;detail=None
        except Exception as exc:ok=False;detail=str(exc)
        checks.append(dict(check='syntax',path=str(p.relative_to(runtime_dir())),ok=ok,error=detail))
    if args.verify_resources:
        for row in read(ROOT/'config/resources.lock.json'):
            path=resources_dir()/Path(row['path']).relative_to('resources');ok=path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
            checks.append(dict(check='resource_hash',path=row['path'],ok=ok))
        for row in read(ROOT/'config/external_adapters.lock.json'):
            path=cfg[row['resource']]/row['file']
            ok=path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
            checks.append(dict(check='external_adapter_hash',path=row['file'],ok=ok))
    modules=dict(text=['torch','transformers','peft','bitsandbytes','sentence_transformers','lmformatenforcer','numpy','PIL','psutil'],visual=['torch','transformers','diffusers','peft','bitsandbytes','numpy','PIL','psutil'])
    for label,mods in modules.items():
        code='import importlib.util,json; print(json.dumps({n:importlib.util.find_spec(n) is not None for n in '+repr(mods)+'}))'
        result=subprocess.run([str(cfg[label+'_python']),'-c',code],capture_output=True,text=True,encoding='utf-8')
        found=json.loads(result.stdout) if result.returncode==0 else {}
        checks.append(dict(check='module_availability',environment=label,ok=all(found.values()) and len(found)==len(mods),detail=found,error=result.stderr if result.returncode else None))
    report=dict(success=all(c['ok'] for c in checks),checks=checks,note='Does not prove GPU inference, aesthetic quality or clean-machine installation.')
    dest=runtime_dir()/'check_installation.json';dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
    for row in checks:
        if not row['ok']:print('FAIL',row)
    print('Checks:',len(checks),'passed:',sum(c['ok'] for c in checks),'report:',dest)
    raise SystemExit(0 if report['success'] else 1)

if __name__=='__main__':main()
