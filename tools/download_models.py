"""Explicit download of the recorded public base-model revisions; no private adapters."""
import argparse
import os
from pathlib import Path
from project_paths import ROOT,settings,read

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model',choices=['qwen','bge','pixart'],required=True);args=parser.parse_args()
    names={'qwen':'Qwen/Qwen3-4B','bge':'BAAI/bge-m3','pixart':'PixArt-alpha/PixArt-Sigma-XL-2-1024-MS'}
    repo=names[args.model];revision=read(ROOT/'config/project.json')['model_snapshots'][repo]
    # Network access is an explicit operation; inference remains offline.
    for key in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE'):os.environ.pop(key,None)
    from huggingface_hub import snapshot_download
    kwargs=dict(repo_id=repo,revision=revision)
    if args.model=='pixart':kwargs['local_dir']=str(settings()['pixart_model'])
    print(snapshot_download(**kwargs))

if __name__=='__main__':main()
