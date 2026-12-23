"""Contradicciones logísticas reconocibles, sin redactar ni exigir repetir datos.

Control conservador complementario al auditor semántico. No resuelve cualquier
fecha en lenguaje natural, topónimos arbitrarios ni equivalencia de lugares.
"""
import datetime
import re
import unicodedata

VERSION = 'logistica-v1'
FIELDS = ('titulo', 'subtitulo', 'descripcion', 'cta', 'lema')
MONTHS = ('enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre').split()
WEEKDAYS = 'lunes martes miercoles jueves viernes sabado domingo'.split()


def plain(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value).casefold())
                   if not unicodedata.combining(c))


def negated_before(text, start):
    return bool(re.search(r'\bno\s+(?:(?:sera|se realizara|es|el|la)\s+){0,3}$', text[max(0, start-50):start]))


def dates(value):
    text = plain(value)
    pattern = r'\b(\d{1,2})\s+de\s+(' + '|'.join(MONTHS) + r')(?:\s+(?:de|del)\s+(\d{4}))?\b'
    rows = [(int(m[1]), MONTHS.index(m[2])+1, int(m[3]) if m[3] else None)
            for m in re.finditer(pattern, text)]
    rows += [(int(m[1]), int(m[2]), int(m[3]) if m[3] else None)
             for m in re.finditer(r'\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b', text)]
    return rows


def times(value, allowed=None):
    # El minuto es obligatorio sin indicador horario; no confundir días o cifras
    # del tema con horas. Se admite reloj de 24 h y 12 h con a. m./p. m.
    text = plain(value)
    pattern = r'(?<![\d:])(\d{1,2})(?::(\d{2}))?\s*(a\s*\.?\s*m\b\.?|p\s*\.?\s*m\b\.?|m\.|horas?\b|h\b)?'
    rows = []
    for match in re.finditer(pattern, text):
        hour, minute = int(match[1]), int(match[2] or 0)
        suffix = re.sub(r'[.\s]', '', match[3] or '')
        if not match[2] and not suffix:
            continue
        if hour > 23 or minute > 59:
            continue
        if suffix in ('am', 'pm', 'm'):
            if not 1 <= hour <= 12:
                continue
            hour = hour % 12 + (12 if suffix in ('pm', 'm') else 0)
        value = hour * 60 + minute
        # «2:00» no contradice por sí solo «2:00 p. m.»; es ambiguo. Una
        # indicación explícita de mañana/tarde o 24 h sí conserva su significado.
        if not suffix and allowed and value not in allowed and 1 <= hour <= 12:
            alternatives = {hour % 12 * 60 + minute, (hour % 12 + 12) * 60 + minute}
            if alternatives & allowed:
                value = min(alternatives & allowed)
        rows.append(value)
    return rows


VENUES = {
    'auditorio': r'\bauditorio\b',
    'salon': r'\b(?:salon|sala)\s+de\s+reuniones\b|\bsalon\b(?!\s+auditorio)',
    'biblioteca': r'\bbiblioteca\b',
    'laboratorio': r'\blaboratorio\b',
    'cancha': r'\bcancha\b',
    'cafeteria': r'\b(?:cafeteria|comedor)\b',
    'virtual': r'\b(?:virtual|en linea)\b',
}


def alerts(data, content):
    confirmed_dates = dates(data.get('fecha') or '')
    confirmed_times = set(times(data.get('hora') or ''))
    place = plain(data.get('lugar') or '')
    confirmed_venues = {key for key, pattern in VENUES.items() if re.search(pattern, place)}
    result = []
    for field in FIELDS:
        original = content.get(field) or ''
        text = plain(original)
        # Una cita literal seleccionada y narrada en pasado no es logística del
        # evento actual. No eximir el resto del párrafo ni referencias de estilo.
        from contexto_historico import references
        for reference in references(data):
            body = plain(reference.partition('\n')[2]).strip()
            if body and re.search(r'\b(?:se realizo|se celebro|tuvo lugar|se llevo a cabo|fue)\b', body):
                text = text.replace(body, '')
        reasons = []
        for day, month, year in dates(text):
            if confirmed_dates and not any(day == d and month == m and
                    (year is None or y is None or year == y) for d, m, y in confirmed_dates):
                reasons.append('Fecha del texto incompatible con la fecha confirmada')
        # Solo derivar día de semana cuando hay una fecha completa y única.
        if len(confirmed_dates) == 1 and confirmed_dates[0][2]:
            day, month, year = confirmed_dates[0]
            try:
                expected = WEEKDAYS[datetime.date(year, month, day).weekday()]
            except ValueError:
                expected = None
            if expected:
                for weekday in WEEKDAYS:
                    match = re.search(r'\b(?:el|este|proximo|dia)\s+' + weekday + r'\b', text)
                    if weekday != expected and match and not negated_before(text, match.start()):
                        reasons.append(f'Dia de semana incompatible: corresponde {expected}, no {weekday}')
        if confirmed_times and any(value not in confirmed_times for value in times(text, confirmed_times)):
            reasons.append('Hora del texto incompatible con el horario confirmado')
        # No convertir una mención temática («conoce la biblioteca») en lugar del
        # evento. Solo detectar ubicaciones explícitas de un tipo reconocible.
        for key, pattern in VENUES.items():
            if not confirmed_venues or key in confirmed_venues:
                continue
            matches = re.finditer(r'\b(?:en|lugar\s*:)\s+(?:(?:el|la|un|una)\s+)?(?:' + pattern + ')', text)
            if any(not negated_before(text, match.start()) for match in matches):
                reasons.append('Tipo de lugar distinto del confirmado: ' + key)
        for reason in dict.fromkeys(reasons):
            result.append(dict(campo=field, texto=original, motivo=reason,
                               control=VERSION, datos_confirmados={k: data.get(k) for k in ('fecha', 'hora', 'lugar')}))
    return result


def precheck_audit(source):
    """Solo rechazo anticipado; nunca una vía rápida de aprobación."""
    issues = alerts(source['entrada_usuario'], source['contenido_generado'])
    if not issues:
        return None
    return dict(valid=False, unsupported_claims=list(dict.fromkeys(row['texto'] for row in issues)),
                reason='; '.join(dict.fromkeys(row['motivo'] for row in issues)),
                deterministic_alerts=issues, audit_version=VERSION,
                model_inference=False, human_approval=False,
                scope='Rechazo previo por contradicciones logisticas; no es auditoria semantica completa.')
