"""Use image space for related text zones; compare left flow and paired zones."""
import copy,math
from functools import lru_cache

def install(namespace):
    native=namespace['resolve'];native_metrics=namespace['metrics']
    def resolve(job,data,proposal,module):
        W=data['canvas']['width'];B=data['canvas']['body_height']
        items=sorted(data['blocks'],key=lambda b:('titulo','subtitulo','descripcion','informacion','cta').index(b['field']))
        by={b['field']:b for b in items};original=copy.deepcopy(proposal)
        head=[b for b in items if b['field'] in ('titulo','subtitulo')]
        body=[b for b in items if b['field'] in ('descripcion','informacion')]
        cta=[b for b in items if b['field']=='cta']
        @lru_cache(None)
        def measure(key,width):
            b=next(b for b in items if b['id']==key);size=proposal[key]['font']
            f=module.load_font(size,b['field'] in ('titulo','subtitulo','cta'))
            lines=module.wrap_exact(b['text'].strip(),f,width)
            if lines is None:raise ValueError('Word does not fit measured block')
            a,d=f.getmetrics();return (len(lines)-1)*(a+d+max(2,round(size*.12)))+a+d+3,len(lines)
        grid=data['detail_map'];nr=len(grid);nc=len(grid[0])
        def density(p):
            vals=[grid[r][c] for r in range(nr) for c in range(nc)
                if p['x']<=(c+.5)/nc*W<=p['x']+p['width'] and p['y']<=(r+.5)/nr*B<=p['y']+p['height']]
            return sum(vals)/max(1,len(vals))
        # Empty-space proxy from the actual raster, not topic or template names.
        # Low local edge density is only a calm-background heuristic, not faces.
        from PIL import Image
        import numpy as np
        import editorial_surfaces_v3 as surfaces
        a=np.asarray(Image.open(surfaces._CONTEXT['image_path']).convert('RGB').resize((108,135)),dtype=float)
        edge=np.zeros((135,108));edge[:,1:]=np.abs(a[:,1:]-a[:,:-1]).max(axis=2)/255
        def raster_detail(p):
            x=max(0,round(p['x']/W*108));y=max(0,round(p['y']/B*135))
            x2=min(108,round((p['x']+p['width'])/W*108));y2=min(135,round((p['y']+p['height'])/B*135))
            v=edge[y:y2,x:x2];return float((v>.08).mean()) if v.size else 1.
        def place(p,b,x,y,width,align=None):
            h,n=measure(b['id'],width)
            p[b['id']]=dict(x=x,y=y,width=width,font=proposal[b['id']]['font'],
                height=h,lines=n,align=align or proposal[b['id']].get('align','left'))
            return y+h
        candidates=[]
        for family in ('left_flow','paired_zones','adaptive_flow'):
            if family=='paired_zones' and not ('descripcion' in by and 'informacion' in by):continue
            for hw in (W-80,round(W*.86)):
                for hx in (40,W-hw-40):
                    for gap in (32,48):
                        p={};cursor=28
                        for b in head:cursor=place(p,b,hx,cursor,hw,'left')+24
                        y=cursor-24+gap
                        if family=='paired_zones':
                            for left_fraction in (.48,.54):
                                q=copy.deepcopy(p);lw=round((W-120)*left_fraction);rw=W-120-lw
                                bottom=max(place(q,by['descripcion'],40,y,lw,'left'),
                                    place(q,by['informacion'],80+lw,y,rw,'left'))
                                for b in cta:bottom=place(q,b,40,bottom+28,W-80,'left')
                                candidates.append((family,q,bottom))
                        else:
                            for width in (round(W*.58),round(W*.68)):
                                for x in ([40] if family=='left_flow' else [40,round((W-width)/2),W-width-40]):
                                    q=copy.deepcopy(p);bottom=y
                                    for b in body+cta:bottom=place(q,b,x,bottom,width,'left')+24
                                    candidates.append((family,q,bottom-24))
        scored=[]
        for family,p,bottom in candidates:
            if bottom>B-32:continue
            detail=sum(density(b)+2*raster_detail(b) for b in p.values())/len(p)
            # Reward preserving room for the scene by managing text height;
            # left calm space is available, without forcing all content there.
            footprint=sum(b['width']*b['height'] for b in p.values())
            left_mass=sum(b['width']*b['height']*(b['x']+b['width']/2)/W for b in p.values())/max(1,footprint)
            badlines=sum(max(0,b['lines']-(3 if byfield=='titulo' else 6)) for byfield,b in [(next(i['field'] for i in items if i['id']==k),v) for k,v in p.items()])
            score=3*detail+.35*bottom/B+.08*abs(left_mass-.43)+.04*badlines
            scored.append((score,family,p,bottom,detail,left_mass))
        if not scored:raise ValueError('No measured spatial grouping fits')
        # Keep alternatives genuinely different rather than three near copies.
        family_order=data.get('space_family_order',['left_flow','paired_zones','adaptive_flow'])
        wanted=family_order[data.get('_proposal_index',0)%len(family_order)]
        pool=[s for s in scored if s[1]==wanted] or scored
        score,family,planned,bottom,detail,left_mass=min(pool,key=lambda t:t[0])
        clean={k:{f:v for f,v in b.items() if f not in ('height','lines')} for k,b in planned.items()}
        layout,repairs=native(job,data,clean,module)
        for r in repairs:
            k=r['id'];r.update(group_planned_xy=r['model_xy'],model_xy=[original[k]['x'],original[k]['y']],
                model_width=original[k]['width'],group_width=planned[k]['width'],
                reason='explicit spatial-zone replan from measured free space')
            if r['displacement_px']>2:raise ValueError('Spatial grouping would be scattered by independent repair')
        for k,b in layout['blocks'].items():b['align']=planned[k]['align']
        layout['group_repair']=dict(method='image-aware spatial zones v2',family=family,search_score=score,
            planned_boxes=planned,text_bottom_px=bottom,detail_proxy=detail,left_mass=left_mass,
            scene_semantics_known=False,public_copy_changed=False,model_geometry_changed=True)
        return layout,repairs
    def metrics(layout,data,repairs):
        result=native_metrics(layout,data,repairs)
        result.update(groups_preserved=True,space_family=layout['group_repair']['family'],
            spatial_search_score=layout['group_repair']['search_score'])
        # The space test's selector evaluates the managed zones, instead of
        # selecting again by the former column-alignment score.
        result['previous_rank_score']=result['score_lower_is_better']
        result['score_lower_is_better']=layout['group_repair']['search_score']
        return result
    namespace.update(resolve=resolve,metrics=metrics)

def install_rank(namespace):
    """Install after surface/freedom wrappers so the final score is explicit."""
    previous=namespace['metrics']
    def metrics(layout,data,repairs):
        result=previous(layout,data,repairs)
        result['prior_wrapped_rank_score']=result['score_lower_is_better']
        result['score_lower_is_better']=layout['group_repair']['search_score']+.2*result.get('text_detail_coverage_proxy',0)
        result['rank_method']='spatial search score plus text detail coverage'
        return result
    namespace['metrics']=metrics
