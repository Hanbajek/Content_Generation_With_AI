"""Criterio compartido del proyecto para texto, adornos y escena central."""

def integration_policy():
    return dict(version='central-scene-protection-v1',
        text_over_decorations=True,text_over_central_scene=False,
        allow_heuristic_subject_overlay=False,
        minimum_contrast=4.5,
        protected='Protagonistas y elementos esenciales de su accion, incluidos rostros, manos y objetos centrales.',
        available='Fondos, figuras, texturas, degradados y adornos pueden quedar detras de textos o paneles.',
        fallback='Si no hay regiones protegidas fiables o no cabe el texto legible, mantener composicion separada.',
        scope='Criterio de composicion del proyecto; regiones inferidas por VLM, no garantia ni norma oficial.')


def graphical_treatment_requested(brief):
    """Senal orientativa para no convertir un pedido grafico en foto documental."""
    import re
    import unicodedata
    facts=brief.get('datos_confirmados') or {}
    text=' '.join(str(facts.get(k) or '') for k in ('concepto_visual','solicitud_original'))
    text=''.join(c for c in unicodedata.normalize('NFD',text.casefold()) if not unicodedata.combining(c))
    clauses=re.split(r'[.!?;\n]',text)
    return any(re.search(r'\b(?:decoracion\w*|adornos?|figuras?|siluetas?|geometric\w*|fotomontaje)\b',clause)
               and not re.search(r'\b(?:sin|no|evita\w*)\b',clause) for clause in clauses)


def prefer_background_overlay(job,image_path,assessment,fallback_layout,fallback_metrics):
    """Solo medir superposicion si existen regiones centrales protegidas.

    No modifica textos ni inventa coordenadas del protagonista. Ante falta de
    espacio vuelve al plan separado calculado por el flujo.
    """
    import copy
    policy=job.get('visual_integration_policy') or {}
    if not policy.get('text_over_decorations'):
        return fallback_layout,fallback_metrics
    try:
        if not policy.get('allow_heuristic_subject_overlay',False):
            raise ValueError('La cobertura central del VLM no esta verificada; mantener toda la escena libre de texto. Superposicion heuristica desactivada tras detectar omisiones de objetos y cuerpos.')
        if not assessment.get('protected_regions'):
            raise ValueError('Sin regiones centrales protegidas; no arriesgar superposicion.')
        from layout_automatico import propose_layout
        from componer import validate_geometry
        overlay_job=copy.deepcopy(job)
        overlay_job.setdefault('composition_plan',{})['text_panels']=True
        layout,metrics=propose_layout(overlay_job,image_path,assessment,allow_background_overlay=True)
        validate_geometry(layout)
        if metrics['contrast_min_p10']<policy.get('minimum_contrast',4.5):
            raise ValueError('Contraste insuficiente sobre el fondo.')
        layout['visual_integration_policy']=copy.deepcopy(policy)
        metrics.update(image_text_separated=False,layout_kind='protected_scene_background_overlay',
            visual_integration=dict(status='background_overlay',central_regions_source='VLM',
                decorations_may_be_covered=True,central_scene_may_be_covered=False,
                model_grouping_preserved=False))
        return layout,metrics
    except (ValueError,KeyError,TypeError) as exc:
        metrics=copy.deepcopy(fallback_metrics)
        metrics['visual_integration']=dict(status='separated_fallback',reason=str(exc))
        return fallback_layout,metrics
