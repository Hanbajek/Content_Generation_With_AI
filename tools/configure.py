"""Materialize relocatable sources into the ignored runtime tree."""
import hashlib
import json
import shutil
from pathlib import Path
from project_paths import ROOT,settings,expand,read,runtime_dir,resources_dir

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    cfg=settings();app=runtime_dir()/'app';records=[];resources=resources_dir()
    for p in sorted((ROOT/'src').rglob('*')):
        if not p.is_file():continue
        dest=app/p.relative_to(ROOT/'src');dest.parent.mkdir(parents=True,exist_ok=True)
        text=expand(p.read_text('utf-8'),cfg)
        if dest.suffix=='.py':compile(text,str(dest),'exec')
        if dest.suffix=='.json':json.loads(text)
        dest.write_text(text,'utf-8')
        records.append(dict(source=p.relative_to(ROOT).as_posix(),source_sha256=sha(p),materialized=dest.relative_to(runtime_dir()).as_posix(),materialized_sha256=sha(dest)))
    for alias in read(ROOT/'config/source_aliases.json'):
        source=app/alias['source'];target=app/alias['target']
        if sha(ROOT/'src'/alias['source'])!=alias['sha256']:
            raise ValueError('Update the audited alias hash after modifying its source: '+alias['source'])
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    for folder in ('adaptador','indice'):
        source=resources/('text_adapter' if folder=='adaptador' else 'text_index')
        if not source.is_dir():raise FileNotFoundError('Missing resource: '+str(source))
        target=app/'template/recursos'/folder
        shutil.copytree(source,target,dirs_exist_ok=True)
    for name in ('library_snapshot.json','style_scaffold.json'):
        source=resources/'template'/name
        if not source.is_file():raise FileNotFoundError('Required reference/scaffold resource: '+str(source))
        dest=app/'template'/name
        dest.write_text(expand(source.read_text('utf-8'),cfg),'utf-8')
    # Original geometry annotations remain immutable. Only their image paths change.
    library=read(resources/'layout_library/biblioteca_relacional.json')
    for e in library['examples']:
        e['image']=(resources/'dataset_visual_unal/images'/Path(e['image'].replace('\\','/')).name).as_posix()
    geometry=runtime_dir()/'assets/geometry.json';geometry.parent.mkdir(parents=True,exist_ok=True)
    geometry.write_text(json.dumps(library,ensure_ascii=False,indent=2),'utf-8')
    # Helpers use scripts/experiment_common.py in the original backend layout.
    scripts=app/'backend/scripts';scripts.mkdir(parents=True,exist_ok=True)
    shutil.copy2(app/'backend/experiment_common.py',scripts/'experiment_common.py')
    (runtime_dir()/'runs').mkdir(parents=True,exist_ok=True)
    (runtime_dir()/'materialization.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf-8')
    print('Configured:',app,'| sources:',len(records))

if __name__=='__main__':main()
