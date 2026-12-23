"""Integration contracts of the relocated copy, without model inference."""
import hashlib
import importlib.util
import json
import sys
import unittest
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from project_paths import runtime_dir
from check_release import source_hash_matches
UI=runtime_dir()/'app/interface'
sys.path.insert(0,str(UI if UI.exists() else ROOT/'src/interface'))

class GuidedContract(unittest.TestCase):
    def test_absent_dependency_is_not_required(self):
        from brief import compile_brief
        b=compile_brief(dict(prompt='Invitación a compartir experiencias de lectura',quantity=3))
        self.assertEqual(b['form']['dependency'],'')
        self.assertEqual(b['form']['quantity'],3)

    def test_invalid_date_prevents_inference(self):
        from brief import compile_brief,BriefError
        with self.assertRaises(BriefError):
            compile_brief(dict(prompt='Encuentro de lectura del campus',date_start='31 de noviembre'))

    def test_optional_copy_preferences_survive(self):
        from brief import compile_brief
        b=compile_brief(dict(prompt='Aviso de mantenimiento del sistema',subtitle='omit',body='include',cta='omit'))
        self.assertEqual((b['form']['subtitle'],b['form']['body'],b['form']['cta']),('omit','include','omit'))

    @unittest.skipUnless(UI.exists(),'Model-runtime integration requires configured resources')
    def test_dynamic_institutional_resource_is_present(self):
        location=runtime_dir()/'app/template/productor/codigo/modulo_rag_qwen'
        sys.path.insert(0,str(location))
        import contexto_institucional
        self.assertIn('institucion',contexto_institucional.context({}))

    @unittest.skipUnless(UI.exists(),'Model-runtime integration requires configured resources')
    def test_visual_stage_uses_a_real_configured_interpreter(self):
        sys.path.insert(0,str(ROOT/'tools'))
        from project_paths import settings
        path=runtime_dir()/'app/template/runner.py'
        spec=importlib.util.spec_from_file_location('portable_runner_test',path)
        runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
        self.assertEqual(runner.VPY.resolve(),settings()['visual_python'].resolve())
        self.assertTrue(runner.VPY.is_file())

class ReleaseContract(unittest.TestCase):
    def test_sources_match_provenance(self):
        manifest=json.loads((ROOT/'config/source_manifest.json').read_text('utf-8'))
        for row in manifest:
            if row.get('excluded_from_public'):continue
            with self.subTest(path=row['repository']):
                self.assertTrue(source_hash_matches(ROOT/row['repository'],row['organized_sha256']))

    def test_source_hash_accepts_only_line_ending_changes(self):
        lf=b'first line\nsecond line\n'
        crlf=lf.replace(b'\n',b'\r\n')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'sample.py'
            for expected_data in (lf,crlf):
                expected=hashlib.sha256(expected_data).hexdigest()
                for actual in (lf,crlf):
                    path.write_bytes(actual)
                    self.assertTrue(source_hash_matches(path,expected))
                for actual in (b'changed line\nsecond line\n',lf+b' ',lf.rstrip(b'\n')):
                    path.write_bytes(actual)
                    self.assertFalse(source_hash_matches(path,expected))

    def test_binary_hash_remains_exact(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'sample.png'
            original=b'first\r\nsecond\r\n'
            expected=hashlib.sha256(original).hexdigest()
            path.write_bytes(original)
            self.assertTrue(source_hash_matches(path,expected))
            path.write_bytes(original.replace(b'\r\n',b'\n'))
            self.assertFalse(source_hash_matches(path,expected))

    def test_private_runtime_assets_are_ignored(self):
        rules=(ROOT/'.gitignore').read_text('utf-8').splitlines()
        for item in ('/private/','/resources/','/runtime/','/.env'):
            self.assertIn(item,rules)

if __name__=='__main__':unittest.main()
