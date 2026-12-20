"""Windows build driver. Build and integration tests are deliberately separate."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parent.parent  # repository root
SRC = ROOT / 'src'
ENV = ROOT / '.build-venv-v2'

class BuildError(RuntimeError):
    pass

class Runner:
    def __init__(self, log):
        self.log = log
        self.env = dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1', PIP_DISABLE_PIP_VERSION_CHECK='1')
        # A user shell's Python settings must not leak into the isolated build.
        for key in ('PYTHONHOME', 'PYTHONPATH'):
            self.env.pop(key, None)
    def write(self, text):
        print(text, flush=True)
        self.log.write(text + '\n')
        self.log.flush()
    def run(self, label, args):
        args = [str(a) for a in args]
        self.write(f'\n=== {label} ===\n{args!r}')
        p = subprocess.Popen(args, cwd=ROOT, env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        assert p.stdout is not None
        with p.stdout:
            for line in p.stdout:
                self.write(line.rstrip('\r\n'))
        if p.wait():
            raise BuildError(f'{label} failed (exit code {p.returncode}). See log above.')
    def prepare(self):
        python = ENV / 'Scripts' / 'python.exe'
        # A damaged or previously incompatible virtual environment is disposable.
        probe = 'import sys, tkinter, pip; print(sys.version, tkinter.TkVersion); assert sys.version_info[:2] == ' + repr(tuple(sys.version_info[:2]))
        if python.exists():
            try:
                self.run('Check existing build environment', [python, '-c', probe])
            except (OSError, BuildError):
                self.write('Recreating incompatible build environment.')
                shutil.rmtree(ENV)
        elif ENV.exists():
            shutil.rmtree(ENV)
        if not python.exists():
            self.run('Create isolated build environment', [sys.executable, '-m', 'venv', ENV])
        self.run('Check Python and Tcl/Tk', [python, '-c', probe])
        self.run('Install build dependencies', [python, '-m', 'pip', 'install', '--retries', '3', '--timeout', '30', '-r', ROOT / 'scripts' / 'requirements-build.txt'])
        return python
    def build(self, python):
        self.run('Check source syntax', [python, '-m', 'compileall', '-q', *sorted(SRC.glob('*.py'))])
        # Build into a fresh staging directory. Keep a previous successful EXE
        # until its replacement is actually complete.
        staging = ROOT / 'build' / 'output'
        staging.mkdir(parents=True, exist_ok=True)
        exe = staging / 'LANward.exe'
        exe.unlink(missing_ok=True)
        self.run('Compile Windows executable', [python, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--name', 'LANward', '--icon', ROOT/'assets'/'lanward.ico', '--version-file', ROOT/'assets'/'version_info.txt', '--distpath', staging, '--workpath', ROOT/'build'/'pyinstaller', '--specpath', ROOT/'build', '--collect-submodules', 'keyring.backends', '--collect-submodules', 'paramiko', '--collect-all', 'tkinterdnd2', SRC/'localftp.py'])
        if not exe.is_file() or exe.stat().st_size < 1024:
            raise BuildError('PyInstaller finished without a valid output file.')
        with exe.open('rb') as f:
            if f.read(2) != b'MZ':
                raise BuildError('Output is not a Windows PE executable.')
        dest = ROOT / 'dist' / 'LANward.exe'
        dest.parent.mkdir(exist_ok=True)
        try:
            os.replace(exe, dest)
        except PermissionError as e:
            raise BuildError(f'Cannot replace {dest}. Close the running LANward.exe and try again. New executable is in {exe}.') from e
        self.write(f'\nBUILD SUCCESS: {dest} ({dest.stat().st_size:,} bytes)')
    def test(self, python):
        # Never touch the user's production workspace or credentials.
        import tempfile
        with tempfile.TemporaryDirectory(prefix='LANward-test-') as tmp:
            self.env['LOCALAPPDATA'] = tmp
            self.run('Backend tests', [python, SRC/'tests.py'])
            self.run('GUI integration tests', [python, SRC/'gui_tests.py'])
        self.write('TESTS PASSED')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--test-only', action='store_true')
    args = ap.parse_args()
    log_path = ROOT / ('test.log' if args.test_only else 'build.log')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    with log_path.open('w', encoding='utf-8') as log:
        runner = Runner(log)
        runner.write(f'LANward v0.16 | {platform.platform()} | {sys.version} | {sys.executable}\nProject: {ROOT}')
        try:
            if os.name != 'nt':
                raise BuildError('This builder requires Windows. Use build-linux.sh on Linux.')
            python = runner.prepare()
            if args.test_only:
                runner.test(python)
            else:
                runner.build(python)
            return 0
        except Exception:
            runner.write(traceback.format_exc())
            runner.write(f'FAILED. Full log: {log_path}')
            return 1

if __name__ == '__main__':
    raise SystemExit(main())
