"""Real local HTTP preview; never calls /api/generate or starts GPU work."""
import json
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from project_paths import settings,runtime_dir

class HttpContract(unittest.TestCase):
    def test_real_form_preview_and_session(self):
        server=runtime_dir()/'app/interface/server.py'
        if not server.exists():self.skipTest('Run tools/configure.py first')
        cfg=settings()
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        proc=subprocess.Popen([str(cfg['text_python']),'-B','-u',str(server),'--port',str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        base=f'http://127.0.0.1:{port}'
        try:
            for attempt in range(80):
                try:
                    session=json.load(urllib.request.urlopen(base+'/api/session',timeout=1));break
                except OSError:time.sleep(.1)
            else:self.fail('Server did not respond')
            self.assertTrue(session['ready'])
            request=urllib.request.Request(base+'/api/preview',data=json.dumps(dict(prompt='Un encuentro para compartir ideas sobre el campus',quantity=3,cta='omit')).encode(),headers={'Content-Type':'application/json','X-Local-Token':session['token']},method='POST')
            preview=json.load(urllib.request.urlopen(request,timeout=3))
            self.assertEqual(preview['form']['quantity'],3)
            self.assertEqual(preview['form']['cta'],'omit')
            self.assertEqual(preview['form']['dependency'],'')
        finally:
            proc.terminate();proc.wait(timeout=10)

if __name__=='__main__':unittest.main()
