"""Contracts for archive download validation without network or model installs."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('tdg_bootstrap', Path(__file__).resolve().parents[1] / 'tools/bootstrap.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class BootstrapContracts(unittest.TestCase):
    def test_explicit_archive_requires_matching_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'resources.zip'
            path.write_bytes(b'corrupt or unexpected resource package')
            manifest = {'filename': 'resources.zip', 'sha256': '0' * 64}
            with self.assertRaises(ValueError):
                bootstrap.obtain_archive(path, None, manifest, Path(directory) / 'cache')
            manifest['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(bootstrap.obtain_archive(path, None, manifest, Path(directory) / 'cache'), path.resolve())

    def test_download_rejects_insecure_or_credential_urls(self):
        manifest = {'filename': 'resources.zip', 'sha256': '0' * 64}
        with tempfile.TemporaryDirectory() as directory:
            old_root = bootstrap.ROOT
            bootstrap.ROOT = Path(directory) / 'repo'
            try:
                for url in ('http://example.com/resources.zip', 'https://user:secret@example.com/a.zip', None):
                    with self.subTest(url=url), self.assertRaises(ValueError):
                        bootstrap.obtain_archive(None, url, manifest, Path(directory) / 'cache')
            finally:
                bootstrap.ROOT = old_root
