"""Resolver oclusiones contra las regiones medidas, antes de generar la escena."""
import copy
from PIL import Image,ImageDraw


def shifted(nodes,dx,dy):
    result=copy.deepcopy(nodes)
    for n in result:
        if 'points' in n:n['points']=[(x+dx,y+dy) for x,y in n['points']]
        else:n['x']+=dx;n['y']+=dy
    return result


def canvas_shift(group,W,H):
    """Reencuadrar el conjunto completo, no solo el fragmento ya visible."""
    xs=[];ys=[]
    for node in group:
        if 'points' in node:
            xs.extend(p[0] for p in node['points']);ys.extend(p[1] for p in node['points'])
        else:
            r=node.get('r',0);xs.extend((node['x']-r,node['x']+r));ys.extend((node['y']-r,node['y']+r))
    def offset(values,limit):
        lo,hi=min(values),max(values)
        if hi-lo>limit:return (limit-lo-hi)/2
        return max(-lo,min(0.,limit-hi))
    return offset(xs,W),offset(ys,H)


def resolve_visibility(artifact,nodes,W,H,draw_nodes):
    import numpy as np
    scale=min(1,192/W);rw,rh=max(1,round(W*scale)),max(1,round(H*scale))
    blocked=Image.new('L',(rw,rh));pen=ImageDraw.Draw(blocked)
    boxes=[artifact['layout']['visual_area'],*[p for p in artifact['layout']['panels'] if not p.get('transparent')]]
    for b in boxes:pen.rectangle((b['x']*rw,b['y']*rh,(b['x']+b['width'])*rw,(b['y']+b['height'])*rh),fill=255)
    blocked=np.asarray(blocked)>0
    def visibility(group):
        small=copy.deepcopy(group)
        for n in small:
            n.update(color='#FFFFFF',opacity=1.)
            if 'points' in n:n['points']=[(x*scale,y*scale) for x,y in n['points']]
            else:
                for key in ('x','y','r'):n[key]*=scale
            if 'width' in n:n['width']*=scale
        image,_=draw_nodes(Image.new('RGB',(rw,rh),'black'),small,1.)
        mask=np.asarray(image)[:,:,0]>0;total=int(mask.sum());shown=int((mask & ~blocked).sum())
        return shown/max(1,total),shown,total
    result=[];report=[]
    for index in range(len(artifact['ornaments'])):
        group=[n for n in nodes if n['layer']==index]
        if not group:raise ValueError('La capa ornamental no produjo geometria: '+str(index))
        fraction,shown,total=visibility(group);dx=dy=0.;first=group[0]
        minimum=max(3,round(rw*rh*(.00025 if first['function']=='connector' else .0008)))
        if fraction<.20 or shown<minimum or any(canvas_shift(group,W,H)):
            b=first['anchor_box'];x=(b['x']+b['width']/2)*W;y=(b['y']+b['height']/2)*H
            if 'points' in first:
                xs=[p[0] for n in group for p in n.get('points',[])];ys=[p[1] for n in group for p in n.get('points',[])]
                cx=(min(xs)+max(xs))/2 if xs else x;cy=(min(ys)+max(ys))/2 if ys else y
            else:cx,cy=first['x'],first['y']
            candidates=[(b['x']*W,y),((b['x']+b['width'])*W,y),(x,b['y']*H),(x,(b['y']+b['height'])*H)]
            scored=[(shown>=minimum,shown,fraction,0.,0.,0.,total)]
            ox,oy=canvas_shift(group,W,H)
            candidates.append((cx+ox,cy+oy))
            for px,py in candidates:
                proposed=shifted(group,px-cx,py-cy)
                ox,oy=canvas_shift(proposed,W,H)
                tx,ty=px-cx+ox,py-cy+oy
                proposed=shifted(group,tx,ty);f,s,t=visibility(proposed)
                scored.append((s>=minimum,s,f,-(tx**2+ty**2),tx,ty,t))
            best=max(scored)
            if best[1]>shown:
                _,shown,fraction,_,dx,dy,total=best;group=shifted(group,dx,dy)
        if shown==0:raise ValueError('Adorno completamente oculto o fuera del lienzo. Cambiar anclaje, escala o funcion de la capa '+str(index)+'.')
        report.append(dict(layer=index,anchor=first['anchor'],function=first['function'],
            visible_fraction=fraction,visible_mask_pixels=shown,mask_pixels=total,
            visible_canvas_fraction=shown/(rw*rh),minimum_visible_mask_pixels=minimum,
            automatic_offset_pixels=[dx,dy],status='visible' if fraction>=.12 else 'mostly_occluded',
            scope='Mascara geometrica de escena y paneles; no evalua pertinencia semantica ni belleza.'))
        result.extend(group)
    return result,report
