"""Install the documented environments/resources and launch the guided interface."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verified_archive(path, expected):
    if digest(path) != expected:
        raise ValueError('El paquete de recursos no coincide con el SHA-256 publicado.')
    return path


def obtain_archive(local, url, manifest, cache):
    if local:
        return verified_archive(local.resolve(), manifest['sha256'])
    bundled = ROOT.parent / 'recursos_externos' / manifest['filename']
    if bundled.is_file():
        return verified_archive(bundled, manifest['sha256'])
    if not url:
        raise ValueError('Falta publicar el paquete de recursos. Indique --resources-url URL_HTTPS o --resources-archive RUTA_ZIP; consulte config/resources_download.json.')
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError('La descarga necesita una URL HTTPS sin credenciales.')
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / manifest['filename']
    if target.exists():
        return verified_archive(target, manifest['sha256'])
    temporary = target.with_suffix('.zip.part')
    print('Descargando paquete de recursos...', flush=True)
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'TDG-UNAL-installer'})
        with urllib.request.urlopen(request, timeout=120) as response:
            if urllib.parse.urlsplit(response.geturl()).scheme != 'https':
                raise ValueError('La redireccion de descarga debe mantener HTTPS.')
            with temporary.open('wb') as output:
                shutil.copyfileobj(response, output, 1024 * 1024)
        verified_archive(temporary, manifest['sha256'])
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def run(python, *arguments):
    subprocess.run([str(python), '-B', '-X', 'utf8', *map(str, arguments)], cwd=ROOT, check=True)


def install_environment(label):
    folder = ROOT / ('.venv-' + label)
    python = folder / 'Scripts/python.exe'
    if not python.exists():
        run(sys.executable, '-m', 'venv', folder)
    requirements = ROOT / 'requirements' / (label + '.txt')
    constraints = ROOT / 'requirements' / ('constraints-' + label + '.txt')
    signature = hashlib.sha256(requirements.read_bytes() + constraints.read_bytes() + sys.version.encode()).hexdigest()
    marker = folder / 'tdg_dependencies.sha256'
    if not marker.exists() or marker.read_text('ascii').strip() != signature:
        run(python, '-m', 'pip', 'install', '-r', requirements)
        marker.write_text(signature, encoding='ascii')
    return python


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resources-url')
    parser.add_argument('--resources-archive', type=Path)
    parser.add_argument('--setup-only', action='store_true')
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    if os.name != 'nt' or sys.version_info[:2] != (3, 11):
        raise ValueError('Esta instalacion requiere Windows y Python 3.11.')
    os.environ.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    sys.path.insert(0, str(ROOT / 'tools'))
    from project_paths import resources_dir, runtime_dir
    resources = resources_dir()
    archive = None
    if not resources.exists() or not any(resources.iterdir()):
        manifest = json.loads((ROOT / 'config/resources_download.json').read_text('utf-8'))
        # Fail before large dependency downloads if the resource package is unavailable.
        archive = obtain_archive(args.resources_archive, args.resources_url or manifest.get('url'), manifest, runtime_dir() / 'downloads')
    if not (ROOT / '.env').exists():
        shutil.copy2(ROOT / '.env.example', ROOT / '.env')
    from project_paths import settings
    cfg = settings()
    for label in ('text', 'visual'):
        expected = ROOT / ('.venv-' + label) / 'Scripts/python.exe'
        if cfg[label + '_python'] != expected.resolve():
            raise ValueError('La configuracion usa un interprete personalizado. Use los comandos manuales del README para conservar esa configuracion.')
    print('Preparando entornos. La primera instalacion descarga varios GB.', flush=True)
    text_python = install_environment('text')
    visual_python = install_environment('visual')
    if archive:
        run(text_python, 'tools/install_resources.py', '--archive', archive)
    for model, python in (('qwen', text_python), ('bge', text_python), ('pixart', visual_python)):
        run(python, 'tools/download_models.py', '--model', model)
    run(text_python, 'tools/configure.py')
    run(text_python, 'tools/check_installation.py', '--verify-resources')
    if not args.setup_only:
        run(text_python, 'tools/run_interface.py', '--open', '--port', args.port)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('No se pudo completar la preparacion:', exc, file=sys.stderr)
        sys.exit(1)
