"""Synthetic transfer regressions; no external network or provenance claims."""
import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import source_delivery as delivery

DATA = b'synthetic preferred source\n' * 100
DIGEST = hashlib.sha256(DATA).hexdigest()


@contextlib.contextmanager
def server(actions):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            calls.append(self.path)
            action = actions[min(len(calls) - 1, len(actions) - 1)]
            if callable(action):
                action(self)
            else:
                self.send_response(action)
                self.send_header('Content-Length', str(len(DATA) if action == 200 else 0))
                self.end_headers()
                if action == 200:
                    self.wfile.write(DATA)

    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{httpd.server_port}/component.tar.gz', calls
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


class DownloadTests(unittest.TestCase):
    def test_ubuntu_does_not_retry_same_retained_fallback_or_bad_hash(self):
        import json
        import urllib.error
        import ubuntu_sources
        for failure in (urllib.error.URLError('HTTP 404'), ValueError('Checksum mismatch')):
            with self.subTest(failure=type(failure).__name__), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / 'demo_1'
                target.mkdir()
                url = 'https://launchpad.net/demo.dsc'
                (target / 'publication.json').write_text(json.dumps({'entries': [{'source_package_name': 'demo',
                    'source_package_version': '1', 'distro_series_link': '/noble', 'status': 'Published',
                    'component_name': 'main', 'self_link': 'https://api.launchpad.net/source/1'}]}))
                (target / 'urls.json').write_text(json.dumps([url]))
                (target / 'record.json').write_text(json.dumps({'files': [{'path': 'demo_1/demo.dsc', 'url': url}]}))
                calls = []
                def fetch(url, path, expected=None, **options):
                    if path.name == 'demo.dsc':
                        calls.append(url)
                        raise failure
                    return {}
                with patch.object(ubuntu_sources, 'download', side_effect=fetch), self.assertRaises(type(failure)):
                    ubuntu_sources.capture('demo', '1', root)
                self.assertEqual(calls, [url])

    def test_ubuntu_fallback_keeps_exact_size_hash_and_shared_deadline(self):
        import json
        import urllib.error
        import ubuntu_sources
        dsc = 'Source: demo\nVersion: 1\nChecksums-Sha256:\n ' + DIGEST + ' ' + str(len(DATA)) + ' demo.tar.gz\n'
        seen = []
        def fetch(url, path, expected=None, **options):
            if path.name == 'publication.json':
                path.write_text(json.dumps({'entries': [{'source_package_name': 'demo',
                    'source_package_version': '1', 'distro_series_link': '/noble',
                    'status': 'Published', 'component_name': 'main', 'self_link': 'https://api.launchpad.net/source/1'}]}))
            elif path.name == 'urls.json':
                path.write_text(json.dumps(['https://launchpad.net/demo.dsc', 'https://launchpad.net/demo.tar.gz']))
            elif path.name == 'demo.dsc':
                path.write_text(dsc)
            else:
                seen.append((url, expected, options))
                if 'archive.ubuntu.com' in url:
                    raise urllib.error.URLError('HTTP 404')
                path.write_bytes(DATA)
            return {'url': url, 'sha256': delivery.sha256(path), 'size': path.stat().st_size}
        with tempfile.TemporaryDirectory() as directory, patch.object(ubuntu_sources, 'download', side_effect=fetch):
            result = ubuntu_sources.capture('demo', '1', Path(directory))
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0][1], DIGEST)
        self.assertEqual(seen[1][1], DIGEST)
        self.assertEqual(seen[0][2]['expected_size'], len(DATA))
        self.assertEqual(seen[0][2]['deadline'], seen[1][2]['deadline'])
        self.assertEqual(result['files'][-1]['url'], 'https://launchpad.net/demo.tar.gz')

    def test_real_429_then_success_and_bounded_backoff(self):
        import urllib.error
        for statuses, count, succeeds in [([429, 200], 2, True), ([503], 4, False), ([404], 1, False), ([403], 1, False)]:
            with self.subTest(statuses=statuses), tempfile.TemporaryDirectory() as directory, \
                 server(statuses) as (url, calls), patch.object(delivery.time, 'sleep') as sleep:
                target = Path(directory) / 'source'
                if succeeds:
                    delivery.download(url, target, DIGEST, expected_size=len(DATA))
                    self.assertEqual(target.read_bytes(), DATA)
                else:
                    with self.assertRaises(urllib.error.URLError):
                        delivery.download(url, target, DIGEST)
                    self.assertEqual(list(Path(directory).iterdir()), [])
                self.assertEqual(len(calls), count)
                self.assertEqual([c.args[0] for c in sleep.call_args_list], [2, 4, 8][:count - 1])

    def test_real_incomplete_transfer_retries_whole_file(self):
        def partial(handler):
            handler.send_response(200)
            handler.send_header('Content-Length', str(len(DATA)))
            handler.end_headers()
            handler.wfile.write(DATA[:100])
        with tempfile.TemporaryDirectory() as directory, server([partial, 200]) as (url, calls), \
             patch.object(delivery.time, 'sleep'):
            target = Path(directory) / 'source'
            delivery.download(url, target, DIGEST)
            self.assertEqual(target.read_bytes(), DATA)
            self.assertEqual(len(calls), 2)
            self.assertEqual(list(Path(directory).iterdir()), [target])

    def test_actual_size_cap_without_content_length(self):
        def unbounded(handler):
            handler.send_response(200)
            handler.end_headers()
            handler.wfile.write(DATA)
        with tempfile.TemporaryDirectory() as directory, server([unbounded]) as (url, calls):
            with self.assertRaisesRegex(ValueError, 'size'):
                delivery.download(url, Path(directory) / 'source', max_bytes=10)
            self.assertEqual(len(calls), 1)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_existing_files_checked_without_network_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory, server([200]) as (url, calls):
            target = Path(directory) / 'source'
            target.write_bytes(DATA)
            inode = target.stat().st_ino
            self.assertEqual(delivery.download(url, target, DIGEST, expected_size=len(DATA))['sha256'], DIGEST)
            for options in ({'expected': '0' * 64}, {'expected_size': len(DATA) + 1}, {'max_bytes': 10}):
                with self.assertRaises(ValueError):
                    delivery.download(url, target, **options)
            self.assertEqual(target.read_bytes(), DATA)
            self.assertEqual(target.stat().st_ino, inode)
            self.assertEqual(calls, [])
            link = Path(directory) / 'link'
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                delivery.download(url, link, DIGEST)
            self.assertTrue(link.is_symlink())
            self.assertEqual(calls, [])

    def test_stale_temp_not_reused_or_clobbered(self):
        with tempfile.TemporaryDirectory() as directory, server([200]) as (url, calls):
            target = Path(directory) / 'source'
            stale = Path(directory) / 'source.tmp'
            stale.write_bytes(b'old partial')
            delivery.download(url, target, DIGEST)
            self.assertEqual(target.read_bytes(), DATA)
            self.assertEqual(stale.read_bytes(), b'old partial')
            self.assertEqual(len(calls), 1)

    def test_concurrent_destination_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'source'
            def concurrent(arguments, remaining):
                Path(arguments[1]).write_bytes(DATA)
                target.write_bytes(b'concurrent owner')
                return {'sha256': DIGEST, 'size': len(DATA)}
            with patch.object(delivery, '_attempt', side_effect=concurrent), self.assertRaises(FileExistsError):
                delivery.download('https://example.invalid/component', target, DIGEST)
            self.assertEqual(target.read_bytes(), b'concurrent owner')
            self.assertEqual(list(Path(directory).iterdir()), [target])

    def test_expired_deadline_and_backoff_budget_fail_without_extra_attempt(self):
        import time
        with tempfile.TemporaryDirectory() as directory, patch.object(delivery, '_attempt') as attempt:
            with self.assertRaisesRegex(ValueError, 'deadline'):
                delivery.download('https://example.invalid/component', Path(directory) / 'source', deadline=time.monotonic() - 1)
            attempt.assert_not_called()
            attempt.return_value = {'error': 'HTTP 503', 'http': 503, 'retry': True}
            with patch.object(delivery.time, 'sleep') as sleep, self.assertRaisesRegex(ValueError, 'deadline'):
                delivery.download('https://example.invalid/component', Path(directory) / 'source', total_timeout=1)
            self.assertEqual(attempt.call_count, 1)
            sleep.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_permanent_transport_and_local_io_errors_not_retried(self):
        import ssl
        import socket
        failures = [ssl.SSLCertVerificationError('sensitive'), socket.gaierror(socket.EAI_NONAME, 'sensitive'),
                    PermissionError('sensitive'), ValueError('sensitive')]
        for error in failures:
            with self.subTest(error=type(error).__name__), patch.object(delivery.urllib.request, 'urlopen', side_effect=error):
                result = delivery._transfer('https://example.invalid/public', 'unused', DIGEST, None, 10000, 1, False)
                self.assertFalse(result.get('retry'))
                self.assertNotIn('sensitive', str(result))

    def test_failure_diagnostic_public_url_without_sensitive_parts(self):
        import urllib.error
        url = 'https://user:password@example.invalid/component.tar.gz?token=secret#private'
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()) as log, \
             patch.object(delivery, '_attempt', return_value={'error': 'HTTP 404', 'http': 404}):
            with self.assertRaises(urllib.error.URLError):
                delivery.download(url, Path(directory) / 'source')
            self.assertIn('https://example.invalid/component.tar.gz', log.getvalue())
            for value in ('password', 'token', 'secret', 'private', 'user:'):
                self.assertNotIn(value, log.getvalue())

    def test_transient_network_failures_are_classified_without_details(self):
        import errno
        import http.client
        import socket
        import urllib.error
        failures = [TimeoutError('sensitive'), ConnectionResetError('sensitive'),
                    http.client.IncompleteRead(b'sensitive'), http.client.RemoteDisconnected('sensitive'),
                    OSError(errno.ENETUNREACH, 'sensitive'), OSError(errno.EHOSTUNREACH, 'sensitive'),
                    socket.gaierror(socket.EAI_AGAIN, 'sensitive')]
        for error in failures:
            for wrapped in (error, urllib.error.URLError(error)):
                with self.subTest(error=type(error).__name__, wrapped=type(wrapped).__name__), \
                     patch.object(delivery.urllib.request, 'urlopen', side_effect=wrapped):
                    result = delivery._transfer('https://example.invalid/public', 'unused', DIGEST,
                                                None, 10000, 1, False)
                    self.assertTrue(result.get('retry'), result)
                    self.assertNotIn('sensitive', str(result))

    def test_partial_socket_timeout_retries_from_zero(self):
        def stall(handler):
            handler.send_response(200)
            handler.send_header('Content-Length', str(2 * 1024 * 1024))
            handler.end_headers()
            handler.wfile.write(b'x' * (1024 * 1024))
            handler.wfile.flush()
            threading.Event().wait(0.6)
        with tempfile.TemporaryDirectory() as directory, server([stall, 200]) as (url, calls), \
             patch.object(delivery.time, 'sleep'):
            target = Path(directory) / 'source'
            delivery.download(url, target, DIGEST, socket_timeout=0.15)
            self.assertEqual(target.read_bytes(), DATA)
            self.assertEqual(len(calls), 2)
            self.assertEqual(list(Path(directory).iterdir()), [target])

    def test_declared_size_bound_and_exact_size(self):
        with tempfile.TemporaryDirectory() as directory, server([200]) as (url, calls):
            target = Path(directory) / 'source'
            with self.assertRaisesRegex(ValueError, 'size'):
                delivery.download(url, target, DIGEST, max_bytes=10)
            with self.assertRaisesRegex(ValueError, 'size'):
                delivery.download(url, target, DIGEST, expected_size=len(DATA) + 1)
            self.assertEqual(len(calls), 2)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_total_deadline_stops_partial_transfer_and_cleans(self):
        import time
        def stall(handler):
            handler.send_response(200)
            handler.send_header('Content-Length', str(len(DATA)))
            handler.end_headers()
            handler.wfile.write(DATA[:1])
            handler.wfile.flush()
            time.sleep(2)
        with tempfile.TemporaryDirectory() as directory, server([stall]) as (url, calls):
            started = time.monotonic()
            with self.assertRaisesRegex(ValueError, 'deadline'):
                delivery.download(url, Path(directory) / 'source', DIGEST,
                                  total_timeout=0.8, socket_timeout=10)
            self.assertLess(time.monotonic() - started, 1.8)
            self.assertEqual(len(calls), 1)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_bad_hash_never_promoted_or_retried(self):
        with tempfile.TemporaryDirectory() as directory, server([200]) as (url, calls):
            target = Path(directory) / 'source'
            with self.assertRaisesRegex(ValueError, 'Checksum'):
                delivery.download(url, target, '0' * 64)
            self.assertEqual(len(calls), 1)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_deadline_bounds_slow_drip_not_just_idle_sockets(self):
        import time
        def drip(handler):
            handler.send_response(200)
            handler.send_header('Content-Length', str(len(DATA)))
            handler.end_headers()
            try:
                for _ in range(100):
                    handler.wfile.write(b'x')
                    handler.wfile.flush()
                    threading.Event().wait(0.03)
            except (BrokenPipeError, ConnectionResetError):
                pass
        with tempfile.TemporaryDirectory() as directory, server([drip]) as (url, calls):
            started = time.monotonic()
            with self.assertRaisesRegex(ValueError, 'deadline'):
                delivery.download(url, Path(directory) / 'source', DIGEST, total_timeout=0.8, socket_timeout=0.4)
            self.assertLess(time.monotonic() - started, 1.8)
            self.assertEqual(calls, ['/component.tar.gz'])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_parallel_collectors_use_independent_workers_and_temp_paths(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as directory, server([200]) as (url, calls), ThreadPoolExecutor(max_workers=4) as pool:
            targets = [Path(directory) / str(n) for n in range(4)]
            results = list(pool.map(lambda target: delivery.download(url, target, DIGEST), targets))
            self.assertEqual([r['sha256'] for r in results], [DIGEST] * 4)
            self.assertEqual(len(calls), 4)
            self.assertEqual(set(Path(directory).iterdir()), set(targets))
            self.assertTrue(all(p.read_bytes() == DATA for p in targets))

    def test_real_503_then_success(self):
        with tempfile.TemporaryDirectory() as directory, server([503, 200]) as (url, calls), \
             patch.object(delivery.time, 'sleep'):
            target = Path(directory) / 'source'
            result = delivery.download(url, target, DIGEST)
            self.assertEqual(target.read_bytes(), DATA)
            self.assertEqual(result, {'url': url, 'sha256': DIGEST, 'size': len(DATA)})
            self.assertEqual(len(calls), 2)
            self.assertEqual(list(Path(directory).iterdir()), [target])


if __name__ == '__main__':
    unittest.main()
