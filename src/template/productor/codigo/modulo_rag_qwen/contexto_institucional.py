"""Identidad del proyecto, separada de hechos actuales y ejemplos del RAG."""
import json
from pathlib import Path

PROFILE=Path(__file__).with_suffix('.json')

def context(data):
    # No permite que un campo libre del pedido cambie la fuente institucional.
    # Un consumidor que no trabaje para esta institución puede desactivarla.
    if data.get('usar_contexto_institucional',True) is False:return {}
    profile=json.loads(PROFILE.read_text(encoding='utf-8'))
    return dict(profile)

def evidence(data):
    profile=context(data)
    if not profile:return ''
    return 'Institución del proyecto: '+profile['institucion']+'; nombre corto: '+profile['nombre_corto']+'; sigla: '+profile['sigla']+'. Sólo identidad; no confirma condiciones de participación ni beneficios.'
