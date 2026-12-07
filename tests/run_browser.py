"""Jalankan suite browser dengan server localhost milik proses ini sendiri."""
import json
import os
from datetime import datetime, timezone
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import threading
import time
from browser_support import BROWSER_NAME

ROOT = Path(__file__).resolve().parent.parent
SUITES = ('e2e.py', 'edge.py', 'layout.py', 'reliability.py', 'startup.py', 'sync.py', 'legacy.py')
ADDRESS = ('127.0.0.1', 8787)
SERVER_HANDLER = runpy.run_path(str(ROOT / 'serve.py'))['Handler']


class QuietHandler(SERVER_HANDLER):
    def log_message(self, *args):
        pass


def stop_suite(process):
    # Grup baru hanya berisi proses tes ini dan browser turunannya.
    try:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGTERM)
        elif process.poll() is None:
            process.terminate()
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=5)


def run_suite(name, output):
    print(f'RUN tests/{name} [{BROWSER_NAME}]', flush=True)
    log_path = output / f'{BROWSER_NAME}-{Path(name).stem}.log'
    if log_path.is_symlink():
        raise RuntimeError(f'Log pengujian tidak boleh berupa symlink: {log_path.name}')
    started = time.monotonic()
    with log_path.open('w', encoding='utf-8') as log:
        process = subprocess.Popen(
            [sys.executable, '-u', str(ROOT / 'tests' / name)],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=os.name == 'posix',
        )
        try:
            code = process.wait(timeout=240)
        except subprocess.TimeoutExpired:
            print(f'TIMEOUT tests/{name}', file=sys.stderr, flush=True)
            code = 124
        finally:
            stop_suite(process)
    print(log_path.read_text(encoding='utf-8'), end='', flush=True)
    print(f'EXIT tests/{name}: {code}', flush=True)
    return {
        'suite': name, 'exit_code': code,
        'status': 'passed' if code == 0 else 'failed',
        'elapsed_seconds': round(time.monotonic() - started, 3),
        'log': str(log_path.relative_to(ROOT)),
    }


def wait_for_server():
    for _ in range(50):
        connection = HTTPConnection(*ADDRESS, timeout=1)
        try:
            connection.request('HEAD', '/')
            response = connection.getresponse()
            response.read()
            if response.status == 200:
                return
        except OSError:
            pass
        finally:
            connection.close()
        time.sleep(0.1)
    raise RuntimeError('Server pengujian belum siap setelah 5 detik.')


def main():
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / '.cache/ms-playwright'))
    output = ROOT / 'tests/output'
    if output.is_symlink():
        raise RuntimeError('Direktori hasil pengujian tidak boleh berupa symlink.')
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / 'browser-suite-result.json'
    if report_path.is_symlink():
        raise RuntimeError('Laporan pengujian tidak boleh berupa symlink.')
    report = {
        'started_at': datetime.now(timezone.utc).isoformat(),
        'browser': BROWSER_NAME, 'status': 'failed', 'suites': [],
    }
    if BROWSER_NAME == 'webkit':
        report['browser_note'] = 'Playwright WebKit adalah pengganti engine, bukan pengujian Safari asli.'
    server = worker = None
    previous_handlers = {}

    def interrupted(signum, _frame):
        raise KeyboardInterrupt(f'Pengujian dihentikan oleh sinyal {signum}.')

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.signal(signum, interrupted)
        server = ThreadingHTTPServer(ADDRESS, partial(QuietHandler, directory=str(ROOT)))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        wait_for_server()
        suites = (*SUITES, *(('accessibility.py',) if (ROOT / 'tests/accessibility.py').is_file() else ()))
        for name in suites:
            report['suites'].append(run_suite(name, output))
        if all(item['exit_code'] == 0 for item in report['suites']):
            report['status'] = 'passed'
    except (OSError, RuntimeError, KeyboardInterrupt) as error:
        report['error'] = str(error) or 'Pengujian dibatalkan.'
        print(report['error'], file=sys.stderr, flush=True)
    finally:
        if worker is not None and worker.is_alive():
            server.shutdown()
            worker.join(timeout=5)
            if worker.is_alive():
                report['status'] = 'failed'
                report['error'] = 'Thread server pengujian belum berhenti.'
        if server is not None:
            server.server_close()
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        report_path.write_text(json.dumps(report, indent=2) + '\n')
        if server is not None:
            print('Server pengujian localhost dihentikan.', flush=True)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
