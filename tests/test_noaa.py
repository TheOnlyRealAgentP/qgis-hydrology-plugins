"""Downloads on a bad connection, and flows from a file. A small server on this computer plays the bad connection, so no internet is needed."""
import hashlib
import http.server
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hydro import net      # noqa: E402
from hydro.algs import read_flows      # noqa: E402

DATA = os.urandom(3_000_000); MD5 = hashlib.md5(DATA).hexdigest(); net.PIECE = 1 << 20
seen, bad = [], []


class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        part = self.headers.get('Range'); seen.append((self.path, part)); trick = bad.pop(0) if bad else ''
        if self.path == '/gone' or trick == '500':
            self.send_response(404 if self.path == '/gone' else 500); self.end_headers(); return
        a, b = map(int, part[6:].split('-')) if part and self.path != '/whole' else (0, len(DATA) - 1); body = DATA[a:b + 1]
        if trick == 'damage':
            body = b'x' * len(body)
        self.send_response(206 if part and self.path != '/whole' else 200); self.send_header('Content-Length', str(len(body))); self.end_headers()
        self.wfile.write(body[:len(body) // 2] if trick == 'cut' else body)


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{server.server_port}'


def refused(kind, work):
    try:
        work()
    except kind as e:
        return str(e)
    raise AssertionError('should have been refused')


def fetch(name, folder, **kw):
    got = [0]; seen.clear()
    path = net.save(f'{URL}/{name}', os.path.join(folder, name), len(DATA), MD5, lambda n: got.__setitem__(0, got[0] + n), **kw)
    assert Path(path).read_bytes() == DATA and got[0] == len(DATA) and not os.path.exists(path + '.part'); return len(seen)


def test_downloads():
    with tempfile.TemporaryDirectory() as f:
        assert fetch('a', f) == 3 and fetch('a', f) == 0                                      # the second time nothing is asked
        bad[:] = ['', '500', 'cut']; assert fetch('b', f) >= 5                                # a failing server and a lost connection
        Path(f, 'c.part').write_bytes(DATA[:2_000_000]); assert fetch('c', f) == 1            # goes on where it stopped
        Path(f, 'd.part').write_bytes(b'?' * 2_000_000); fetch('d', f)                        # a damaged half is thrown away
        bad[:] = ['damage']; fetch('e', f)
        assert fetch('whole', f) == 1                                                         # a server that can't send parts
        assert 'does not have that file' in refused(net.Trouble, lambda: net.save(URL + '/gone', f + '/g', 5))
        bad[:] = ['damage'] * 6; assert 'damaged twice' in refused(net.Trouble, lambda: net.save(URL + '/h', f + '/h', len(DATA), MD5)); bad.clear()
        assert 'free space' in refused(net.Trouble, lambda: net.room(f, 1e18))


def test_cancel_and_no_internet():
    with tempfile.TemporaryDirectory() as f:
        refused(net.Stopped, lambda: net.save(URL + '/i', f + '/i', len(DATA), MD5, stop=lambda: len(seen) > 1 and seen[-1][0] == '/i'))
        assert os.path.getsize(f + '/i.part') and fetch('i', f) <= 2                          # what was there is kept
    t = time.time(); assert 'internet connection' in refused(net.Trouble, lambda: net._ask('http://127.0.0.1:9/x', tries=2)) and time.time() - t < 5


def test_flows():
    with tempfile.TemporaryDirectory() as f:
        p = Path(f, 'q.csv')
        for text, want in (('feature_id,discharge\n5,10\n6,\n7,nan\n8,-999\n', {5: 10.0}), ('discharge_cfs,feature_id\n100,5\n', {5: 2.8316846592}), ('\ufefffeature_id,streamflow\n5.0,1e1\n\n', {5: 10.0})):
            p.write_text(text, encoding='utf-8'); assert read_flows(p) == want, text
        for text, why in (('feature_id,discharge\n5,ten\n', 'Line 2'), ('feature_id,discharge\n', 'no flows'), ('', 'two columns'), ('5\n', 'two columns')):
            p.write_text(text); assert why in refused(ValueError, lambda: read_flows(p))
        p.write_bytes(bytes(range(128, 256))); assert 'not a CSV' in refused(ValueError, lambda: read_flows(p))


if __name__ == '__main__':
    for name, f in list(globals().items()):
        if name.startswith('test_'):
            f(); print('ok', name)
