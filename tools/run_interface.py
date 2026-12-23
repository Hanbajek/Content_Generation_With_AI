"""Run the separate organized interface, leaving production port 8765 alone."""
import argparse
import os
import subprocess
import sys
from project_paths import ROOT,settings,read,runtime_dir

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int);parser.add_argument('--open',action='store_true');args=parser.parse_args()
    cfg=settings();project=read(ROOT/'config/project.json')
    server=runtime_dir()/'app/interface/server.py'
    if not server.exists():raise SystemExit('Run python tools/configure.py first')
    command=[str(cfg['text_python']),'-X','utf8','-B','-u',str(server),'--port',str(args.port or project['port'])]
    if args.open:command.append('--open')
    print(subprocess.list2cmdline(command),flush=True)
    raise SystemExit(subprocess.call(command,env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1')))

if __name__=='__main__':main()
