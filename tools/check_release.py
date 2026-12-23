"""Audit the exact publication allowlist, not the developer working directory."""
import ast
import hashlib
import json
import re
from pathlib import Path
from project_paths import ROOT, read, runtime_dir

PUBLIC_DIRS=('src','tools','config','docs','examples','tests','requirements','.github')
PUBLIC_ROOT=('README.md','.gitignore','.gitattributes','.env.example','iniciar.ps1','requirements.txt')

def source_hash_matches(path, expected):
    """Accept Git line-ending conversion for UTF-8 sources; binary hashes stay exact."""
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()==expected:
        return True
    if path.suffix.lower() not in ('.py','.md','.json','.txt','.ps1','.js','.html','.css','.yml','.yaml'):
        return False
    try:data.decode('utf-8')
    except UnicodeDecodeError:return False
    lf=data.replace(b'\r\n',b'\n')
    return any(hashlib.sha256(candidate).hexdigest()==expected
               for candidate in (lf,lf.replace(b'\n',b'\r\n')))


def public_files():
    files=[]
    for name in PUBLIC_DIRS:
        for p in (ROOT/name).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo'):
                if p.is_symlink():raise ValueError('Do not publish unreviewed symlinks: '+str(p))
                files.append(p)
    files += [ROOT/name for name in PUBLIC_ROOT if (ROOT/name).is_file()]
    return sorted(set(files))

def inspect_release():
    files=public_files();problems=[]
    patterns=[r'(?i)\b[A-Z]:[/\\]+(?:Users|BetoTDG|conda_envs)',r'hf_[a-zA-Z0-9]{25,}',r'sk-[a-zA-Z0-9_-]{30,}',r'-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----']
    for p in files:
        relative=p.relative_to(ROOT).as_posix()
        if p.stat().st_size>1_000_000:problems.append(dict(path=relative,reason='Public file larger than 1 MB; externalize assets'))
        if p.suffix.lower() in ('.sqlite3','.db','.safetensors','.bin','.pt','.pth','.log','.zip'):
            problems.append(dict(path=relative,reason='Forbidden data/weights/runtime payload'))
        try:text=p.read_text('utf-8-sig')
        except UnicodeError:
            if relative=='examples/demo.jpg' and p.stat().st_size<=300_000:continue
            problems.append(dict(path=relative,reason='Unreviewed binary in code release'));continue
        if p.suffix=='.py':
            try:ast.parse(text)
            except SyntaxError as exc:problems.append(dict(path=relative,reason=str(exc)))
        for pattern in patterns:
            if re.search(pattern,text):problems.append(dict(path=relative,reason='Machine path or credential-like pattern; inspect locally'))
        if p.suffix=='.md':
            for target in re.findall(r'\]\(([^\s)]+)\)',text):
                if target.startswith(('http:','https:','#','mailto:')):continue
                if not (p.parent/target.split('#')[0]).resolve().is_file():problems.append(dict(path=relative,reason='Broken relative document link: '+target))
    for row in read(ROOT/'config/source_manifest.json'):
        if row.get('excluded_from_public'):continue
        path=ROOT/row['repository']
        if not path.is_file() or not source_hash_matches(path,row['organized_sha256']):
            problems.append(dict(path=row['repository'],reason='Provenance hash mismatch'))
    return dict(public_files=len(files),public_bytes=sum(p.stat().st_size for p in files),success=not problems,problems=problems,
                note='Checks publication integrity; inference, scientific validity and licensing require separate evidence.')

def main():
    report=inspect_release();dest=runtime_dir()/'release_check.json';dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['success'] else 1)

if __name__=='__main__':main()
