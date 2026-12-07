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

ROOT = Path(__file__).resolve().parent.parent
SUITES = ('e2e.py', 'edge.py', 'layout.py', 'reliability.py', 'startup.py')
ADDRESS = ('127.0.0.1', 8787)
SERVER_HANDLER = runpy.run_path(str(ROOT / 'serve.py'))['Handler']


class QuietHandler(SERVER_HANDLER):
    def log_message(self, *args):
        pass


def stop_suite(process):
    if process.poll() is not None:
        return
    # Grup baru hanya berisi proses tes ini dan browser turunannya.
    if os.name == 'posix':
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=5)


def run_suite(name):
    print(f'RUN tests/{name}', flush=True)
    process = subprocess.Popen(
        [sys.executable, '-u', str(ROOT / 'tests' / name)],
        cwd=ROOT,
        start_new_session=os.name == 'posix',
    )
    try:
        code = process.wait(timeout=240)
    except subprocess.TimeoutExpired:
        stop_suite(process)
        print(f'TIMEOUT tests/{name}', file=sys.stderr, flush=True)
        code = 124
    except BaseException:
        stop_suite(process)
        raise
    print(f'EXIT tests/{name}: {code}', flush=True)
    return {'suite': name, 'exit_code': code, 'status': 'passed' if code == 0 else 'failed'}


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
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / 'browser-suite-result.json'
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'failed', 'suites': []}
    try:
        server = ThreadingHTTPServer(ADDRESS, partial(QuietHandler, directory=str(ROOT)))
    except OSError as error:
        report['error'] = f'Port 8787 tidak tersedia; server yang sudah ada tidak diubah: {error}'
        report_path.write_text(json.dumps(report, indent=2) + '\n')
        print(report['error'], file=sys.stderr)
        return 1

    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        wait_for_server()
        for name in SUITES:
            report['suites'].append(run_suite(name))
        if all(item['exit_code'] == 0 for item in report['suites']):
            report['status'] = 'passed'
    except (OSError, RuntimeError) as error:
        report['error'] = str(error)
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
        if worker.is_alive():
            report['status'] = 'failed'
            report['error'] = 'Thread server pengujian belum berhenti.'
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        report_path.write_text(json.dumps(report, indent=2) + '\n')
        print('Server pengujian localhost dihentikan.', flush=True)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
