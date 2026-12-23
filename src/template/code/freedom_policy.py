"""Larger type and image overlays; measured boxes stay mutually disjoint.

Image detail is a soft preference, not a full-width forbidden strip. The map is
contrast-based and is not a person/face/object segmentation model.
"""
import copy, math

FONT_RANGES={'titulo':(64,92),'subtitulo':(34,46),'descripcion':(29,36),'informacion':(29,36),'cta':(32,42)}

def detail_penalty(layout,data):
    grid=data['detail_map'];rows=len(grid);cols=len(grid[0]);covered=0.;total=sum(map(sum,grid)) or 1.
    panels=layout.get('panels',[]) or list(layout['blocks'].values())
    for y in range(rows):
        for x in range(cols):
            px=(x+.5)/cols;py=(y+.5)/rows
            if any(p['x']<=px<=p['x']+p['width'] and p['y']<=py<=p['y']+p['height'] for p in panels):covered+=grid[y][x]
    return covered/total

def install(namespace):
    native_resolve=namespace['resolve'];native_metrics=namespace['metrics']
    def resolve(job,data,proposal,module):
        proposal=copy.deepcopy(proposal);constraints=[]
        for block in data['blocks']:
            p=proposal[block['id']];lo,hi=FONT_RANGES[block['field']]
            old=p['font'];p['font']=max(lo,min(hi,int(p['font'])))
            p['width']=max(240,min(data['canvas']['width']-80,int(p['width'])))
            if old!=p['font']:constraints.append(dict(id=block['id'],model_font=old,resolved_font=p['font'],reason='Enforce actual numeric font bounds, not only JSON schema hints'))
        layout,repairs=native_resolve(job,data,proposal,module)
        layout['overlay_policy']=dict(background_and_decorations_may_be_covered=True,scene_detail_is_soft_preference=True,
            source_image_uncut=True,hard_text_overlap_forbidden=True,face_segmentation_available=False)
        layout['font_constraints_applied']=constraints
        # Do not call the composer with the previous full-width protected band.
        layout['protected_regions']=[]
        return layout,repairs
    def metrics(layout,data,repairs):
        result=native_metrics(layout,data,repairs)
        fields={b['field']:b for b in layout['blocks'].values()}
        targets={'titulo':76,'subtitulo':38,'descripcion':32,'informacion':32,'cta':36}
        type_shortfall=sum(max(0,(targets[f]-b['min_font'])/targets[f]) for f,b in fields.items())/len(fields)
        ratio=fields['titulo']['min_font']/max(1,fields.get('descripcion',fields['titulo'])['min_font'])
        hierarchy=max(0,(1.8-ratio)/1.8)
        proximity=0.
        if 'subtitulo' in fields and 'descripcion' in fields:
            a,b=fields['subtitulo'],fields['descripcion']
            proximity=max(0,b['y']-a['y']-a['height']-.07)+max(0,a['y']-b['y']-b['height']-.07)
        detail=detail_penalty(layout,data)
        result.update(detail_covered_fraction_proxy=detail,font_target_shortfall=type_shortfall,title_body_font_ratio=ratio,
                      heading_body_distance_penalty=proximity)
        result['score_lower_is_better']=.12*result['alignment_proxy']+.12*result['horizontal_mass_imbalance']+.14*result['mean_repair_fraction']+.28*detail+.22*type_shortfall+.06*hierarchy+.06*proximity
        return result
    namespace['resolve']=resolve;namespace['metrics']=metrics
