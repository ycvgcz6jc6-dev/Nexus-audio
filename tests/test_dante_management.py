import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
from dante_management import DanteManagement

SETTINGS = {
    'dante_interfaces': ['eth0'], 'dante_interfaces_fixed': False,
    'network_interfaces': [{'name': 'eth0', 'addresses': ['192.0.2.1'], 'running': True}],
}


class DanteManagementTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.settings = dict(SETTINGS)
        self.devices = {
            'tx.local.': {'name': 'Mixer', 'online': True, 'channels': {
                'transmitters': {'1': {'name': 'Main', 'friendly_name': 'Left'}},
                'receivers': {}}, 'subscriptions': []},
            'rx.local.': {'name': 'Amp', 'online': False, 'latency_ms': 1.0,
                          'channels': {'receivers': {'1': {'name': 'Input'}}, 'transmitters': {}},
                          'subscriptions': [
                              {'rx_channel_number': 1, 'tx_device': 'Mixer', 'tx_channel': 'Main',
                               'status': {'state': 'unresolved', 'severity': 'error'}}]},
        }
        case = self

        class Daemon(BaseHTTPRequestHandler):
            def do_GET(self):
                case.calls.append(('GET', self.path))
                if self.path == '/devices':
                    self.respond(case.devices)
                elif self.path == '/settings':
                    self.respond(case.settings)
                elif self.path == '/diagnostics/rx.local.?receiver_history=0':
                    self.respond({'network': {'observed': False}, 'clock': None})
                else:
                    self.send_error(404)

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                case.calls.append(('POST', self.path, data))
                self.respond(SETTINGS)

            def respond(self, obj):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(obj).encode())

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Daemon)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.client = DanteManagement(self.server.server_port)

    def test_inventory_and_matrix_use_stable_ids_and_preserve_unresolved_status(self):
        result, status = self.client.snapshot()
        self.assertEqual(status, 200)
        self.assertEqual(result['state'], 'ok')
        self.assertEqual(result['matrix']['routes'][0]['tx'], ['tx.local.', '1'])
        self.assertEqual(result['matrix']['routes'][0]['rx'], ['rx.local.', '1'])
        self.assertEqual(result['matrix']['routes'][0]['status']['state'], 'unresolved')
        self.assertFalse(result['devices'][1]['online'])
        self.assertIsNone(result['devices'][1]['clock_status'])
        self.assertEqual(self.calls, [('GET', '/devices'), ('GET', '/settings')])

    def test_duplicate_tx_alias_keeps_route_unmapped(self):
        self.devices['second.local.'] = self.devices['tx.local.']
        result, _ = self.client.snapshot()
        route = result['matrix']['routes'][0]
        self.assertIsNone(route['tx'])
        self.assertEqual(route['tx_device'], 'Mixer')

    def test_nic_update_has_one_specific_write_target(self):
        _, status = self.client.select_interfaces({'interfaces': ['eth0']})
        self.assertEqual(status, 200)
        self.assertEqual(self.calls[-1], ('POST', '/settings/network', {'interfaces': ['eth0']}))
        self.calls.clear()
        _, status = self.client.select_interfaces({'interfaces': ['missing']})
        self.assertEqual(status, 400)
        self.assertEqual(self.calls, [('GET', '/settings')])

    def test_empty_disabled_and_invalid_are_distinct(self):
        self.devices = {}
        result, status = self.client.snapshot()
        self.assertEqual((result['state'], status), ('ok', 200))
        self.assertEqual(result['devices'], [])
        self.devices = {'error': 'missing API'}
        result, status = self.client.snapshot()
        self.assertEqual((result['state'], status), ('unavailable', 502))
        result, status = DanteManagement(0).snapshot()
        self.assertEqual((result['state'], status), ('disabled', 200))

    def test_fixed_interfaces_and_missing_diagnostics(self):
        self.settings['dante_interfaces_fixed'] = True
        _, status = self.client.select_interfaces({'interfaces': []})
        self.assertEqual(status, 409)
        self.assertEqual(self.calls, [('GET', '/settings')])
        data, status = self.client.diagnostics('rx.local.')
        self.assertEqual(status, 200)
        self.assertEqual(data, {'clock': None, 'receivers': None, 'network': {'observed': False}})
        self.assertEqual(self.calls[-1], ('GET', '/diagnostics/rx.local.?receiver_history=0'))
        _, status = self.client.diagnostics('unknown.local.')
        self.assertEqual(status, 404)

    def test_gateway_http_entry_points(self):
        # A separate process imports the root app without affecting the legacy tests.
        script = """
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import threading
import main

with main.ThreadingHTTPServer(('127.0.0.1', 0), main.H) as server:
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(base + '/api/dante-management', timeout=5) as response:
            snapshot = json.load(response)
            assert snapshot['state'] == 'ok'
            assert snapshot['matrix']['routes'][0]['tx'] == ['tx.local.', '1']
        with urlopen(base + '/dante-management.html', timeout=5) as response:
            assert b'Matrice TX / RX' in response.read()
        with urlopen(base + '/api/dante', timeout=5) as response:
            assert json.load(response)['native_backend'] == 'Inferno inferno2pipe'
        for path, content_type, action, expected in [
            ('/api/dante-management/subscriptions', 'application/json', 'test', 404),
            ('/api/dante-management/interfaces', 'text/plain', '', 415),
            ('/api/dante-management/interfaces', 'application/json', 'select-dante-interfaces', 200),
        ]:
            request = Request(base + path, data=b'{"interfaces":["eth0"]}', headers={
                'Content-Type': content_type, 'X-Nexus-Action': action,
            })
            try:
                with urlopen(request, timeout=5) as response:
                    assert response.status == expected
            except HTTPError as error:
                assert error.code == expected
    finally:
        server.shutdown()
        thread.join()
"""
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / 'options.json').write_text(json.dumps({'dante_management_port': self.server.server_port}))
            (data / 'gateway_config.json').write_text('{"dante_management_port": 0}')
            subprocess.run([sys.executable, '-c', script], cwd=APP, check=True,
                           env={**os.environ, 'NEXUS_DATA_DIR': directory}, timeout=15)
        self.assertEqual(self.calls, [
            ('GET', '/devices'), ('GET', '/settings'), ('GET', '/settings'),
            ('POST', '/settings/network', {'interfaces': ['eth0']}),
        ])
