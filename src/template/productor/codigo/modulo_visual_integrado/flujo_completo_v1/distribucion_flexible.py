"""Agrupar funciones y explorar regiones disponibles sin plantillas por tema."""
import itertools


def flexible_containers(job,groups):
    choices=job['shared_design']['composition'];result=[]
    for group in groups:
        field=group['field'];surface=group.get('surface','inherit');region=group.get('region','auto')
        group=dict(group,surface=surface,region=region)
        together=(field=='titulo' and choices['title_flow']=='continuous') or (field=='descripcion' and choices['body_distribution']=='grouped') or field=='informacion'
        compatible=result and result[-1]['field']==field and all(result[-1][k]==v for k,v in (('role',group['role']),('surface',surface),('region',region)))
        if together and compatible and result[-1]['groups'][-1]['end']==group['start']:
            previous=result[-1]['groups'][-1]
            equal=previous['emphasis']==group['emphasis'] or (field=='titulo' and {previous['emphasis'],group['emphasis']}<= {'normal','strong'})
            if equal:previous['end']=group['end']
            else:result[-1]['groups'].append(group)
        else:result.append(dict(field=field,groups=[group],role=group['role'],surface=surface,region=region))
    if not result or result[0]['field']!='titulo':raise ValueError('Falta titulo completo.')
    return result


def packing_options(cells,n,job,W,B):
    variants=[list(cells)]
    if job.get('shared_design',{}).get('version')=='shared-design-v3' and n>=3:
        for index,(x,y,w,h) in enumerate(cells):
            if w<W*.65 or h<B*.10:continue
            for fraction in (.45,.55):
                gap=W*.018;left=(w-gap)*fraction;right=w-gap-left
                if min(left,right)<W*.23:continue
                variants.append(cells[:index]+[(x,y,left,h),(x+left+gap,y,right,h)]+cells[index+1:])
    for variant in variants:
        if job.get('shared_design',{}).get('composition',{}).get('reading_path')=='columns':
            # Los espacios a ancho completo actuan como cabecera/pie; las
            # regiones interiores se leen por columna, conservando cada funcion.
            wide=[c for c in variant if c[2]>=.85*W]
            narrow=sorted((c for c in variant if c not in wide),key=lambda c:(round(c[0]/W,2),c[1]))
            upper=[c for c in wide if c[1]<B*.5];lower=[c for c in wide if c not in upper]
            variant=upper+narrow+lower
        for cuts in itertools.combinations_with_replacement(range(n+1),len(variant)-1):yield variant,cuts
