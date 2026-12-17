"""Start the actual Gunicorn server briefly and check its HTTP responses."""
from pathlib import Path
import os
import shutil
import socket
import subprocess
from urllib.request import urlopen

from test_service import request


def main():
    executable = shutil.which('gunicorn')
    if executable is None:
        raise SystemExit('Install requirements-service.txt before running this smoke test.')
    environment = os.environ.copy()
    for name in ('SUBQ_API_KEY', 'CLAUSEWAKE_LIVE_TOKEN'):
        environment.pop(name, None)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        fd = listener.fileno()
        with subprocess.Popen(
            [executable, '--bind', f'fd://{fd}', 'service:app'],
            pass_fds=(fd,), cwd=Path(__file__).resolve().parent, env=environment,
        ) as server:
            try:
                base = f'http://127.0.0.1:{port}'
                health_status, _ = request(base + '/healthz')
                demo_status, demo = request(base + '/demo')
                live_status, _ = request(base + '/live', 'POST')
                assert (health_status, demo_status, demo['mode'], live_status) == (200, 200, 'offline_fixture', 503)
                with urlopen(base + '/preview', timeout=5) as response:
                    assert response.status == 200
                    assert response.headers.get_content_type() == 'text/html'
                    expected = Path(__file__).with_name('clausewake-demo.html').read_bytes()
                    assert response.read() == expected
                print('Gunicorn HTTP smoke passed: preview=200 (matches workspace HTML), demo=200 (offline fixture), live=503')
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == '__main__':
    main()
