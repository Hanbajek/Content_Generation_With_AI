"""Wrapper: registra producto desde antes de cargar pesos; conserva errores reales."""
import json,runpy,sys
from pathlib import Path
from producto import activate
script=Path(sys.argv[1]);sys.argv=sys.argv[1:];sys.path.insert(0,str(script.parent))
output=Path(sys.argv[sys.argv.index('--output')+1]);config=Path(sys.argv[sys.argv.index('--config')+1])
store=activate(output.parent,json.loads(config.read_text('utf-8-sig')))
try:
    runpy.run_path(str(script),run_name='__main__')
except SystemExit as exc:
    store.finish('completed' if exc.code in (None,0) else 'technical_error',None if exc.code in (None,0) else f'Proceso terminado con codigo {exc.code}; revisar registros.')
    raise
except BaseException as exc:
    store.finish('technical_error',f'{type(exc).__name__}: {exc}');raise
else:store.finish('completed')
