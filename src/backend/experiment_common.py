"""Atomic JSON IO used by the current PixArt backend."""
import json,os,time,tempfile
from pathlib import Path

def read(path):
    for attempt in range(8):
        try:return json.loads(Path(path).read_text('utf-8-sig'))
        except (PermissionError,json.JSONDecodeError):
            if attempt==7:raise
            time.sleep(.025*(attempt+1))

def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    descriptor,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    temp=Path(name)
    try:
        with os.fdopen(descriptor,'w',encoding='utf-8') as file:
            json.dump(value,file,ensure_ascii=False,indent=2)
        for attempt in range(12):
            try:os.replace(temp,path);break
            except PermissionError:
                if attempt==11:raise
                time.sleep(min(.025*2**attempt,.3))
    finally:
        temp.unlink(missing_ok=True)
