"""CLI for the same guided interface worker, without a browser."""
import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path
from project_paths import ROOT,settings,runtime_dir

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--request',type=Path,required=True);parser.add_argument('--prepare-only',action='store_true');args=parser.parse_args()
    cfg=settings();ui=runtime_dir()/'app/interface'
    if not (ui/'server.py').is_file():raise SystemExit('Run python tools/configure.py first')
    sys.path.insert(0,str(ui))
    from brief import compile_brief
    form=json.loads(args.request.read_text('utf-8-sig'));brief=compile_brief(form)
    job=ui/'ejecuciones'/('cli_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));job.mkdir(parents=True)
    (job/'brief.json').write_text(json.dumps(brief,ensure_ascii=False,indent=2),'utf-8')
    if args.prepare_only:
        from worker_tipografia_automatica import prepare
        print('Prepared:',prepare(job));return
    command=[str(cfg['text_python']),'-X','utf8','-B','-u',str(ui/'worker_tipografia_automatica.py'),'--job',str(job)]
    print('Job:',job,flush=True)
    code=subprocess.call(command,cwd=ui,env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'))
    state=json.loads((job/'status.json').read_text('utf-8')) if (job/'status.json').exists() else {}
    print('Final status:',state.get('status','unknown'),flush=True)
    raise SystemExit(0 if code==0 and state.get('status')=='completed' else 1)

if __name__=='__main__':main()
