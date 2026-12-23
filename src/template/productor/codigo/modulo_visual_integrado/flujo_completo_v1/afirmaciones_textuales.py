"""Unidades textuales con cobertura completa y offsets; no genera ni corrige texto."""
import re

FIELDS=('titulo','subtitulo','descripcion','cta','lema')


def catalog(content):
    rows=[]
    for field in FIELDS:
        value=content.get(field)
        if not isinstance(value,str) or not value.strip():continue
        # No cortar puntos decimales, direcciones web ni p. m. por sus puntos.
        boundaries=list(re.finditer(r'(?<=[.!?;])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])|\n+',value))
        starts=[0]+[match.end() for match in boundaries]
        ends=[match.start() for match in boundaries]+[len(value)]
        for start,end in zip(starts,ends):
            while start<end and value[start].isspace():start+=1
            while end>start and value[end-1].isspace():end-=1
            if start==end:continue
            rows.append(dict(id=f'A{len(rows)+1:03d}',campo=field,inicio=start,fin=end,texto=value[start:end]))
    return rows


def finalize(data,content,response,evidence):
    expected={row['id']:row for row in catalog(content)}
    evaluations=response.get('afirmaciones')
    if not isinstance(evaluations,dict) or set(evaluations)!=set(expected):
        raise ValueError('La auditoría debe evaluar todas las unidades Axxx, sin omitir ni agregar IDs.')
    checked=[];unsupported=[]
    for identifier,row in expected.items():
        result=evaluations[identifier]
        if not isinstance(result,dict):raise ValueError('Evaluación de afirmación sin objeto.')
        state=result.get('estado');ids=result.get('evidencia_ids');reason=result.get('motivo')
        if state not in ('respaldado','creativo','no_respaldado') or not isinstance(reason,str) or len(reason.strip())<15:
            raise ValueError('Afirmación sin juicio o explicación concreta.')
        if not isinstance(ids,list) or any(not isinstance(key,str) or key not in evidence for key in ids):
            raise ValueError('Una afirmación usa evidencia inexistente.')
        if state=='respaldado' and not ids:raise ValueError('Afirmación respaldada sin evidencia.')
        from creatividad_textual import reconcile
        result=reconcile(data,row['texto'],result)
        state=result['estado'];ids=result['evidencia_ids']
        if state=='no_respaldado':unsupported.append(row['texto'])
        checked.append(dict(**row,**result,evidencia=[evidence[key] for key in ids]))
    return dict(evaluations=checked,unsupported=unsupported,complete=True,
                scope='Revisión por unidades textuales; la segmentación no garantiza una única afirmación semántica por unidad.')
