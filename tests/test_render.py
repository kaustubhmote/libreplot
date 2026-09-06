"""Exercise the actual packaged renderer with disposable Python scripts."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('render', Path(__file__).resolve().parents[1] / 'src/python/render.py')
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.script = self.root / 'figure.py'
        self.status = self.root / 'status.txt'
        self.output = self.root / 'output.png'

    def run_code(self, code, **kwargs):
        self.script.write_text(code, encoding='utf-8')
        return renderer.render(self.script, self.status, self.output, **kwargs)

    def test_syntax_error_after_success_cannot_reuse_output(self):
        self.assertTrue(self.run_code(f'from pathlib import Path\nPath({str(self.output)!r}).write_bytes(b"image")'))
        self.assertFalse(self.run_code('def broken('))
        self.assertIn('SyntaxError', self.status.read_text())
        self.assertFalse(self.output.exists())

    def test_missing_output_is_failure(self):
        self.assertFalse(self.run_code('pass'))
        self.assertIn('nonempty output', self.status.read_text())

    def test_exception_includes_traceback(self):
        self.assertFalse(self.run_code('raise ValueError("plot failed")'))
        self.assertIn('ValueError: plot failed', self.status.read_text())
        self.assertIn('figure.py', self.status.read_text())

    def test_timeout_is_failure(self):
        self.assertFalse(self.run_code('import time; time.sleep(10)', timeout=0.1))
        self.assertIn('timed out', self.status.read_text())

    def test_system_exit_is_failure(self):
        self.assertFalse(self.run_code('raise SystemExit(3)'))
        self.assertIn('code 3', self.status.read_text())
