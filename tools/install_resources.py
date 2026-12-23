"""Verify a supplied research archive before extracting; never invent a URL."""
import argparse
import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from project_paths import ROOT, read, resources_dir

def expected_files():
    files={Path(row['path']).relative_to('resources').as_posix():row for row in read(ROOT/'config/resources.lock.json')}
    for row in read(ROOT/'config/external_adapters.lock.json'):files['pixart_adapter/'+row['file']]=row
    return files

def validate_archive(archive, expected):
    seen=set()
    for info in archive.infolist():
        name=info.filename;parts=PurePosixPath(name)
        if name in seen or '\\' in name or parts.is_absolute() or '..' in parts.parts or ':' in name:
            raise ValueError('Unsafe or duplicate archive member: '+name)
        seen.add(name)
        if name not in expected or info.is_dir() or (info.external_attr>>16)&0o170000==0o120000:
            raise ValueError('Unexpected archive member: '+name)
        if info.file_size!=expected[name]['bytes']:raise ValueError('Size mismatch: '+name)
        digest=hashlib.sha256()
        with archive.open(info) as source:
            for block in iter(lambda:source.read(1024*1024),b''):digest.update(block)
        if digest.hexdigest()!=expected[name]['sha256']:raise ValueError('SHA-256 mismatch: '+name)
    if seen!=set(expected):raise ValueError('Missing resources: '+', '.join(sorted(set(expected)-seen)))

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--verify-only',action='store_true');args=p.parse_args()
    expected=expected_files();target=resources_dir()
    with zipfile.ZipFile(args.archive) as archive:
        validate_archive(archive,expected)
        if args.verify_only:print('Verified resources:',len(expected));return
        if target.exists() and any(target.iterdir()):raise FileExistsError('Use an empty TDG_RESOURCES_DIR; never overwrite existing research resources')
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='tdg-assets-',dir=target.parent) as temp:
            stage=Path(temp)/'resources';stage.mkdir()
            for name in expected:
                destination=stage/name;destination.parent.mkdir(parents=True,exist_ok=True)
                with archive.open(name) as src,destination.open('wb') as dst:shutil.copyfileobj(src,dst)
            if target.exists():target.rmdir() # Verified empty directory only.
            stage.rename(target)
    print('Installed verified resources:',len(expected),'at',target)

if __name__=='__main__':main()
