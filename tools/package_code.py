"""Create a local code-only archive. Does not publish or upload anything."""
import subprocess
import sys
import zipfile
from project_paths import ROOT,runtime_dir
from check_release import public_files

def main():
    subprocess.run([sys.executable,'-B',str(ROOT/'tools/check_release.py')],check=True)
    files=public_files()
    target=runtime_dir()/'TDG_UNAL_codigo_publicacion.zip';target.parent.mkdir(parents=True,exist_ok=True)
    for p in files:
        if p.stat().st_size>10_000_000:raise ValueError('Review large public file: '+str(p.relative_to(ROOT)))
        if p.suffix.lower() in ('.sqlite3','.db','.safetensors','.bin','.pt','.pth'):raise ValueError('Forbidden public payload')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for p in sorted(set(files)):archive.write(p,p.relative_to(ROOT))
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert not any(name.startswith(('resources/','runtime/','private/')) or name=='.env' for name in archive.namelist())
    print('Local code archive:',target,'| files:',len(set(files)))

if __name__=='__main__':main()
