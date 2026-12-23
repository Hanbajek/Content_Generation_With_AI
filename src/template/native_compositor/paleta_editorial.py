"""Paletas de trabajo del prototipo, no catalogo de colores oficiales UNAL."""

def palette(job):
    shared=job.get('shared_design')
    if shared:
        p=shared['palette']
        def contrast(a,b):
            def lum(h):
                cs=[int(h[i:i+2],16)/255 for i in (1,3,5)]
                cs=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in cs]
                return sum(c*w for c,w in zip(cs,(.2126,.7152,.0722)))
            x,y=sorted((lum(a),lum(b)))
            return (y+.05)/(x+.05)
        result={}
        for role in ('encabezado','subencabezado','explicacion','datos','accion','creditos'):
            fill=p['primary'] if role in ('encabezado','creditos') else p['accent'] if role=='accion' else p['secondary']
            base=p['background'] if shared['surfaces'][role]=='none' else fill
            ink=max((p['primary'],'#FFFFFF','#000000'),key=lambda c:contrast(base,c))
            if contrast(base,ink)<4.5:raise ValueError('Paleta sin contraste suficiente para '+role)
            result[role]=(fill,ink)
        return result
    source=job.get('datos_confirmados',{})
    preference=str(source.get('color_palette') or job.get('color_palette') or '').casefold()
    if any(word in preference for word in ('morado','violeta','purple')):
        colors=('#403052','#EDE6F3','#6D4566','#F6EEE4')
    elif any(word in preference for word in ('verde','green')):
        colors=('#234637','#E5EEE6','#37665F','#F3EDDD')
    else:
        colors=('#172338','#DCEBF5','#285E68','#F4ECDF')
    head,data,action,body=colors
    return dict(encabezado=(head,'#ffffff'),subencabezado=(data,'#172338'),datos=(data,'#172338'),accion=(action,'#ffffff'),
        explicacion=(body,'#172338'),creditos=(head,'#ffffff'))

def panel_colors(job,role):return palette(job)[role]
