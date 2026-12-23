"""Continuidad cromatica vectorial: la fotografia/ilustracion original no se edita."""
from PIL import ImageStat

def source_background(source,transform,body_height):
    width,height=source.size;edge=max(1,round(width*.05));strip=max(1,round(height*.05))
    upper=[ImageStat.Stat(source.crop(box)).median for box in ((0,0,edge,strip),(width-edge,0,width,strip))]
    top=tuple(round(sum(c[i] for c in upper)/len(upper)) for i in range(3))
    lower=[ImageStat.Stat(source.crop(box)).median for box in ((0,height-strip,edge,height),(width-edge,height-strip,width,height))]
    # No prolongar cada fila de la imagen: copiaba colores de brazos, raquetas
    # y mesa en franjas. Solo admitir esquinas inferiores compatibles con el fondo.
    compatible=[c for c in lower if max(abs(c[i]-top[i]) for i in range(3))<=80]
    bottom=tuple(round(sum(c[i] for c in compatible)/len(compatible)) for i in range(3)) if compatible else top
    stops={0:top,max(0,transform['y']/body_height):top,min(1,(transform['y']+transform['height'])/body_height):bottom,1:bottom}
    return [dict(offset=offset,color='#'+''.join(f'{c:02x}' for c in color)) for offset,color in sorted(stops.items())]

def paint_background(draw,width,height,stops):
    colors=[(s['offset'],tuple(int(s['color'][i:i+2],16) for i in (1,3,5))) for s in stops]
    segment=0
    for y in range(height):
        position=y/max(1,height-1)
        while segment<len(colors)-2 and position>colors[segment+1][0]:segment+=1
        low,a=colors[segment];high,b=colors[segment+1]
        factor=max(0,min(1,(position-low)/(high-low))) if high>low else 0
        color=tuple(round(x+(z-x)*factor) for x,z in zip(a,b))
        draw.line((0,y,width-1,y),fill=color)

def svg_background(width,height,stops):
    gradient='<defs><linearGradient id="continuidad_fondo" x1="0" y1="0" x2="0" y2="1">'+''.join(f'<stop offset="{s["offset"]:.6f}" stop-color="{s["color"]}"/>' for s in stops)+'</linearGradient></defs>'
    return gradient+f'<rect id="fondo_de_la_misma_base" x="0" y="0" width="{width}" height="{height}" fill="url(#continuidad_fondo)"/>'
