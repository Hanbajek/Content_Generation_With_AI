"""Antecedentes opcionales aportados o seleccionados por el usuario."""
def enabled(data):
    value=data.get('usar_datos_historicos',bool(data.get('datos_historicos') or data.get('ids_historicos_seleccionados')))
    if not isinstance(value,bool):raise ValueError('usar_datos_historicos debe ser booleano.')
    return value

def references(data):
    if not enabled(data):return []
    values=data.get('datos_historicos') or []
    if isinstance(values,str):values=[values]
    if not isinstance(values,list):raise ValueError('datos_historicos debe ser texto o lista de antecedentes.')
    result=[]
    for item in values:
        if isinstance(item,str):text=item;source='Aportado por el usuario'
        elif isinstance(item,dict):text=item.get('texto');source=str(item.get('fuente') or item.get('id') or 'Antecedente seleccionado')
        else:raise ValueError('Antecedente historico sin texto o fuente reconocibles.')
        if not isinstance(text,str) or not text.strip():raise ValueError('El antecedente historico debe contener texto.')
        result.append('ANTECEDENTE HISTORICO (no confirma condiciones actuales). Fuente: '+source+'\n'+text.strip())
    return result

def resolve(data,retrieved):
    """Elegir modo no activa ni refecha convocatorias anteriores."""
    result=dict(data)
    selected=data.get('ids_historicos_seleccionados') or []
    if not isinstance(selected,list) or any(not isinstance(value,str) or not value.strip() for value in selected):
        raise ValueError('ids_historicos_seleccionados debe ser una lista de IDs.')
    if enabled(data) and not data.get('datos_historicos') and selected:
        documents={d.get('id'):d for d in retrieved if d.get('tipo')!='resumen_guia_oficial' and d.get('texto')}
        missing=[identifier for identifier in selected if identifier not in documents]
        if missing:raise ValueError('Antecedentes seleccionados no disponibles entre los resultados: '+', '.join(missing))
        result['datos_historicos']=[dict(id=identifier,fuente=documents[identifier].get('fuente'),texto=documents[identifier]['texto']) for identifier in dict.fromkeys(selected)]
        result['origen_datos_historicos']='Antecedentes seleccionados por el usuario'
    references(result)  # Validar la estructura sin mutar la solicitud original.
    return result
