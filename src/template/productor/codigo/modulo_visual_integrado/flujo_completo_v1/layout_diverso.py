"""Familias editoriales medidas y selección con memoria explícita del lote."""
from PIL import ImageOps
from componer import FIELDS, load_font, wrap_exact, footer_geometry, validate_geometry, luminance
from paleta_editorial import panel_colors


def diverse_panels_layout(job, image, assessment, fallback):
    W, H = job['canvas']['width'], job['canvas']['height']
    band, _, _ = footer_geometry(job)
    B = H-band
    ratio = min(W, H)/1080
    active = [k for k in FIELDS if (job['texts'].get(k) or '').strip()]
    roles = dict(titulo='encabezado', subtitulo='subencabezado', descripcion='explicacion', informacion='datos', cta='accion')
    history = job.get('composition_plan', {}).get('layout_history', [])
    piece_history = job.get('composition_plan', {}).get('layout_piece_history', [])
    candidates = []
    failures = []
    for family in ('editorial_rail', 'image_lead', 'narrative_top'):
        for scale in (1., .9, .8):
            for split in (.48, .54):
                blocks, panels = {}, []
                gap, pad = 18*ratio, 12*ratio
                left, top, width, bottom = .035*W, .025*B, .93*W, .975*B

                def group(keys, x, y, w):
                    cursor = y
                    for key in keys:
                        if key not in active:
                            continue
                        size = round(dict(titulo=70, subtitulo=30, descripcion=31, informacion=29, cta=32)[key]*ratio*scale)
                        f = load_font(size, key in ('titulo', 'cta'))
                        lines = wrap_exact(job['texts'][key], f, w-2*pad)
                        if lines is None:
                            raise ValueError('Palabra que no cabe completa')
                        a, d = f.getmetrics()
                        h = (len(lines)-1)*(a+d+max(2, round(size*.12)))+a+d+2
                        fill, color = panel_colors(job, roles[key])
                        blocks[key] = dict(x=(x+pad)/W, y=(cursor+pad)/B, width=(w-2*pad)/W,
                                           height=h/B, max_font=size, min_font=size, color=color)
                        panels.append(dict(x=x/W, y=cursor/B, width=w/W, height=(h+2*pad)/B,
                                           fields=[key], role=roles[key], fill=fill))
                        cursor += h+2*pad+gap
                    return cursor-gap if cursor>y else y

                try:
                    if family == 'editorial_rail':
                        rail = split*width
                        end = group(['titulo', 'subtitulo', 'descripcion', 'cta'], left, top, rail)
                        if end>bottom:
                            continue
                        x = left+rail+gap
                        w = width-rail-gap
                        info_end = group(['informacion'], x, top, w)
                        info_h = info_end-top
                        # Los datos ocupan el extremo inferior de la columna visual.
                        if 'informacion' in blocks:
                            shift = bottom-info_end
                            blocks['informacion']['y'] += shift/B
                            panels[-1]['y'] += shift/B
                        visual = dict(x=x/W, y=top/B, width=w/W, height=(bottom-top-info_h-gap)/B)
                    elif family == 'image_lead':
                        w = split*width
                        x = left+w+gap
                        header_end = group(['titulo', 'subtitulo', 'informacion'], x, top, width-w-gap)
                        # Imagen al inicio y cabecera lateral; argumento y acción debajo.
                        tail_end = group(['descripcion', 'cta'], left, 0, width)
                        for key in ('descripcion', 'cta'):
                            blocks.pop(key, None)
                        panels[:] = [p for p in panels if p['fields'][0] not in ('descripcion', 'cta')]
                        image_h = bottom-top-gap-tail_end
                        if image_h < max(header_end-top, .30*B):
                            continue
                        visual = dict(x=left/W, y=top/B, width=w/W, height=image_h/B)
                        end = group(['descripcion', 'cta'], left, top+image_h+gap, width)
                        if end>bottom:
                            continue
                    else:
                        end = group(['titulo', 'subtitulo', 'descripcion'], left, top, width)
                        y = end+gap
                        w = split*width
                        visual = dict(x=left/W, y=y/B, width=w/W, height=(bottom-y)/B)
                        end = group(['informacion', 'cta'], left+w+gap, y, width-w-gap)
                        if end>bottom:
                            continue
                    if visual['height']<.24 or visual['width']<.27:
                        continue
                    layout = dict(coordinate_space='normalized_canvas_body', footer_fraction=.1,
                                  blocks=blocks, panels=panels, visual_area=visual, protected_regions=[],
                                  background_mode='source_edge_gradient',
                                  proposal_method='Familias editoriales medidas; selección por legibilidad, imagen y diversidad del lote.',
                                  method_warning='Paleta del prototipo; validación institucional y revisión humana pendientes.')
                    validate_geometry(layout)
                    shown = ImageOps.contain(image, (round(visual['width']*W), round(visual['height']*B)))
                    fraction = shown.width*shown.height/(W*B)
                    if fraction<.12:
                        continue
                    contrasts = []
                    for panel in panels:
                        colors = panel_colors(job, panel['role'])
                        low, high = sorted(luminance(tuple(int(c[i:i+2], 16) for i in (1,3,5))) for c in colors)
                        contrasts.append((high+.05)/(low+.05))
                    if min(contrasts)<4.5:
                        continue
                    score = fraction*250+sum(b['max_font']/ratio for b in blocks.values())*2
                    candidates.append((score, layout, dict(layout_kind=family, packing_score=score,
                        image_area_fraction=fraction, contrast_min_p10=min(contrasts), image_text_separated=True,
                        body_panels=len(panels), dependency_separate=bool(job['texts'].get('dependencia')))))
                except ValueError as exc:
                    failures.append(str(exc))
    try:
        layout, metrics = fallback(job, image, assessment)
        candidates.append((metrics['packing_score'], layout, metrics))
    except ValueError as exc:
        failures.append(str(exc))
    if not candidates:
        raise ValueError('No hay una distribución legible: '+ '; '.join(sorted(set(failures))))
    # Comparar el mejor ajuste de cada familia. La diversidad nunca salva un
    # diseño que no pasó las medidas de texto, contraste e imagen completa.
    best = {}
    for score, layout, metrics in candidates:
        family = metrics['layout_kind']
        if family not in best or score>best[family][0]:
            best[family] = (score, layout, metrics)
    score, layout, metrics = max(best.values(), key=lambda item: (
        -piece_history.count(item[2]['layout_kind']), -history.count(item[2]['layout_kind']), item[0]))
    metrics.update(layouts_measured=len(candidates), regions_considered=len(best),
                   selection_policy='least_used_feasible_family_per_piece_then_batch_then_quality', layout_history=list(history),
                   layout_piece_history=list(piece_history),
                   alternatives=[dict(family=m['layout_kind'], quality=s, prior_uses=history.count(m['layout_kind']))
                                 for s, _, m in best.values()])
    layout['layout_family'] = metrics['layout_kind']
    return layout, metrics


def recent_layout_history(root, limit=12):
    """Historial de composiciones finales vecinas; no cuenta candidatos descartados."""
    import json
    from pathlib import Path
    root = Path(root)
    entries = []
    for state_path in root.parent.glob('*/estado.json'):
        if state_path.parent == root:
            continue
        try:
            state = json.loads(state_path.read_text(encoding='utf-8-sig'))
            if state.get('status') != 'completed_draft':
                continue
            selected = state.get('selected') or {}
            family = selected.get('layout_metrics', {}).get('layout_kind')
            if family:
                entries.append((state_path.stat().st_mtime, family))
        except (OSError, ValueError, AttributeError):
            continue
    return [family for _, family in sorted(entries, reverse=True)[:limit]]
