"""Resource provenance matters: reject corruption, traversal and missing members."""
import hashlib
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from install_resources import validate_archive

class ResourceContract(unittest.TestCase):
    def check(self, contents, expected):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:
            for name,data in contents:z.writestr(name,data)
        buffer.seek(0)
        with zipfile.ZipFile(buffer) as z:validate_archive(z,expected)

    def test_valid_small_research_archive(self):
        self.check([('index.json',b'{}')],{'index.json':dict(bytes=2,sha256=hashlib.sha256(b'{}').hexdigest())})

    def test_modified_data_is_not_accepted(self):
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            self.check([('index.json',b'[]')],{'index.json':dict(bytes=2,sha256=hashlib.sha256(b'{}').hexdigest())})

    def test_missing_resource_is_not_accepted(self):
        with self.assertRaisesRegex(ValueError,'Missing'):
            self.check([],{'index.json':dict(bytes=2,sha256=hashlib.sha256(b'{}').hexdigest())})

    def test_resource_paths_cannot_escape_destination(self):
        for name in ('../outside','/outside','C:/outside','folder\\outside'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.check([(name,b'')],{})

if __name__=='__main__':unittest.main()
