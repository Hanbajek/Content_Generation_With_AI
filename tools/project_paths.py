"""Portable paths for the organized copy. No changes to models or production."""
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def data_path(name, default):
    """Paths to large data/results can live outside a clone."""
    values={}
    envfile=ROOT/'.env'
    if envfile.exists():
        for line in envfile.read_text('utf-8-sig').splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                k,v=line.split('=',1);values[k.strip()]=v.strip().strip('"').strip("'")
    value=os.environ.get(name,values.get(name,default))
    p=Path(value).expanduser()
    return (ROOT/p).resolve() if not p.is_absolute() else p.resolve()

def runtime_dir():return data_path('TDG_RUNTIME_DIR','runtime')

def resources_dir():return data_path('TDG_RESOURCES_DIR','resources')

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def settings():
    values={}
    local=ROOT/'private/paths.local.json'
    if local.exists():values.update(read(local))
    envfile=ROOT/'.env'
    if envfile.exists():
        for line in envfile.read_text('utf-8-sig').splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                k,v=line.split('=',1);values[k.strip().lower()]=v.strip().strip('"').strip("'")
    for key in ('text_python','visual_python','pixart_model','pixart_adapter'):
        value=os.environ.get('TDG_'+key.upper(),values.get('tdg_'+key,values.get(key)))
        if not value:raise ValueError('Configure TDG_'+key.upper()+' in .env or environment')
        p=Path(value).expanduser()
        values[key]=(ROOT/p).resolve() if not p.is_absolute() else p.resolve()
    app=runtime_dir()/'app'
    resources=resources_dir()
    revisions=read(ROOT/'config/project.json')['model_snapshots']
    hub=Path(os.environ.get('HF_HUB_CACHE',str(Path(os.environ.get('HF_HOME',str(Path.home()/'.cache/huggingface')))/'hub')))
    qwen_default=hub/'models--Qwen--Qwen3-4B/snapshots'/revisions['Qwen/Qwen3-4B']
    bge_default=hub/'models--BAAI--bge-m3/snapshots'/revisions['BAAI/bge-m3']
    values['tokens']={
        'TEXT_PYTHON':values['text_python'],'VISUAL_PYTHON':values['visual_python'],
        'FLOW':app/'flow','TEMPLATE':app/'template','UI':app/'interface','STUDY':app/'backend',
        'RUNS':runtime_dir()/'runs','TYPOGRAPHY':resources/'typography_library',
        'GEOMETRY':runtime_dir()/'assets/geometry.json','DATASET':resources/'dataset_visual_unal',
        'FONTS':resources/'institutional/fonts','IDENTIFIERS':resources/'institutional/identifiers',
        'PIXART_MODEL':values['pixart_model'],'PIXART_ADAPTER':values['pixart_adapter'],
        'TEXT_ADAPTER':resources/'text_adapter','PROJECT_DATA':app/'project',
        'QWEN_MODEL':data_path('TDG_QWEN_MODEL',str(qwen_default)),
        'BGE_MODEL':data_path('TDG_BGE_MODEL',str(bge_default)),
        'ARCHIVE':runtime_dir()/'disabled_legacy_paths',
    }
    return values

def expand(text, values=None):
    tokens=(values or settings())['tokens']
    for key,value in tokens.items():text=text.replace('@@'+key+'@@',Path(value).as_posix())
    if '@@' in text:
        import re
        missing=re.findall(r'@@[A-Z_]+@@',text)
        if missing:raise ValueError('Unresolved path tokens: '+str(set(missing)))
    return text
