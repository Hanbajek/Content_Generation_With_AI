"""Identificador raster trazable y geometria conservadora para borradores."""
import hashlib
import json
import math
from pathlib import Path
from PIL import Image

ASSETS = Path('@@IDENTIFIERS@@')


def default_identity(variant='lateral', ink='negro'):
    if variant not in ('lateral', 'central') or ink not in ('negro', 'verde'):
        raise ValueError('Aplicacion automatica disponible: lateral o central sobre blanco. Circular requiere definir su aplicacion.')
    manifest = json.loads((ASSETS/'manifest.json').read_text(encoding='utf-8-sig'))
    record = next(row for row in manifest['identificadores'] if row['variante']==variant and row['tinta']==ink)
    return dict(path=str(ASSETS/record['archivo']), sha256=record['sha256'], variant=variant,
                ink=ink, provenance=record, master_vector=False, official_authenticity_verified=False)


def identity_geometry(job, footer_fraction=.1):
    W,H = job['canvas']['width'], job['canvas']['height']
    identity = job.get('identity_resource')
    baseline = H-round(H*(1-footer_fraction))
    if not identity:
        return baseline, None
    path = Path(identity['path'])
    if hashlib.sha256(path.read_bytes()).hexdigest()!=identity['sha256']:
        raise ValueError('El identificador no coincide con su SHA256 registrado.')
    if identity['variant'] not in ('central','lateral') or identity['ink'] not in ('negro','verde'):
        raise ValueError('Variante no habilitada para esta banda blanca.')
    with Image.open(path) as image:
        sw,sh = image.size
    # Limite de escala 1: no ampliar un JPG recortado. Una sola escala en SVG.
    fraction=float(identity.get('display_width_fraction',.30))
    if not .10<=fraction<=.30:raise ValueError('Ancho de presentación del identificador fuera del intervalo operativo.')
    scale = min(1., W*fraction/sw, H*.16/(sh*1.5))
    w,h = sw*scale,sh*scale
    # Usar la altura TOTAL como cota superior a la del escudo. Reserva >= 1/4
    # de la altura del escudo sin afirmar una medicion exacta de sus limites.
    padding = h/4
    band = max(baseline, math.ceil(h+2*padding))
    y = H-band+(band-h)/2
    x = W-padding-w if identity['variant']=='lateral' else (W-w)/2
    clear = [x-padding,y-padding,w+2*padding,h+2*padding]
    if min(clear[:2])<0 or clear[0]+clear[2]>W+1e-6 or clear[1]+clear[3]>H+1e-6:
        raise ValueError('No cabe el area de proteccion del identificador.')
    return band, dict(box_px=[x,y,w,h],clear_space_box_px=clear,padding_px=padding,
                      source_size=[sw,sh],scale=scale,
                      protection_method='conservative_quarter_total_asset_height',
                      protection_geometry_pass=True,position=identity['variant'],
                      white_background=True,aspect_ratio_preserved=True,no_upscale=scale<=1,
                      physical_minimum_status='pending_output_size_or_dpi',
                      source_sha256=identity['sha256'],master_vector=False,
                      official_authenticity_verified=False,institutional_approval=False)
