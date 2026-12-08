"""Adapter for the local NetAudio HTTP API v1."""
from collections import defaultdict
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import json
from urllib.parse import quote


class DaemonError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def _object(value):
    if not isinstance(value, dict):
        raise DaemonError('invalid_response')
    return value


def _label(channel, number):
    return channel.get('friendly_name') or channel.get('name') or number


def _inventory(records):
    devices = []
    matrix = {'tx': [], 'rx': [], 'routes': []}
    transmitters = defaultdict(set)

    for identity, record in records.items():
        record = _object(record)
        name = record['name']
        devices.append({
            **{field: record.get(field) for field in (
                'ipv4', 'kind', 'model_id', 'mac_address', 'last_seen',
                'latency_ms', 'sample_rate_hz', 'clock_status', 'clock_observed_at',
                'diagnostics_summary',
            )},
            'id': identity, 'name': name, 'online': record['online'],
        })
        channels = _object(record['channels'])
        for direction, key in [('tx', 'transmitters'), ('rx', 'receivers')]:
            for number, channel in _object(channels[key]).items():
                channel_id = [identity, number]
                matrix[direction].append({
                    'id': channel_id, 'device_name': name, 'name': _label(channel, number),
                })
                if direction == 'tx':
                    for alias in (identity, record.get('server_name'), name):
                        if alias and channel.get('name'):
                            transmitters[(alias, channel['name'])].add(tuple(channel_id))

    for identity, record in records.items():
        for subscription in record['subscriptions']:
            device = subscription.get('tx_device')
            channel = subscription.get('tx_channel')
            if not (device or channel):
                continue
            candidates = transmitters.get((device, channel), ())
            matrix['routes'].append({
                'rx': [identity, str(subscription['rx_channel_number'])],
                'tx': list(next(iter(candidates))) if len(candidates) == 1 else None,
                'tx_device': device, 'tx_channel': channel,
                'status': subscription.get('status'),
            })
    return devices, matrix


class DanteManagement:
    def __init__(self, port, *, starting=False):
        self.port = port
        self.starting = starting

    def _request(self, method, path, body=None):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=2)
        headers = {'NetAudio-API-Version': '1', 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        try:
            connection.request(method, path, None if body is None else json.dumps(body), headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise DaemonError(f'daemon_http_{response.status}',
                                      response.status if response.status in (404, 409) else 502)
                limit = 8 * 1024 * 1024
                payload = response.read(limit + 1)
                if len(payload) > limit:
                    raise DaemonError('response_too_large')
                return _object(json.loads(payload))
        except (OSError, HTTPException):
            raise DaemonError('daemon_unreachable') from None
        except ValueError:
            raise DaemonError('invalid_response') from None
        finally:
            connection.close()

    def _settings(self):
        data = self._request('GET', '/settings')
        return self._network_settings(data)

    @staticmethod
    def _network_settings(data):
        keys = ('dante_interfaces', 'network_interfaces', 'dante_interfaces_fixed')
        if not (isinstance(data.get(keys[0]), list)
                and isinstance(data.get(keys[1]), list)
                and isinstance(data.get(keys[2]), bool)):
            raise DaemonError('invalid_network_settings')
        return {key: data[key] for key in keys}

    def snapshot(self):
        if self.starting:
            return {'state': 'unavailable', 'error': 'embedded_daemon_unavailable'}, 503
        if not self.port:
            return {'state': 'disabled'}, 200
        try:
            devices, matrix = _inventory(self._request('GET', '/devices'))
        except DaemonError as error:
            return {'state': 'unavailable', 'error': str(error)}, 502
        except (AttributeError, KeyError, TypeError):
            return {'state': 'unavailable', 'error': 'invalid_response'}, 502
        try:
            network = self._settings()
            network_error = None
        except DaemonError as error:
            network, network_error = None, str(error)
        return {
            'state': 'ok', 'observed_at': datetime.now(timezone.utc).isoformat(),
            'devices': devices, 'matrix': matrix, 'network': network,
            'network_error': network_error,
        }, 200

    def diagnostics(self, device):
        if not self.port:
            return {'error': 'disabled'}, 409
        if not device or device in ('.', '..') or len(device) > 512:
            return {'error': 'invalid_device'}, 400
        try:
            path = '/diagnostics/' + quote(device, safe='') + '?receiver_history=0'
            data = self._request('GET', path)
            return {key: data.get(key) for key in ('clock', 'receivers', 'network')}, 200
        except DaemonError as error:
            return {'error': str(error)}, error.status

    def select_interfaces(self, data):
        if not self.port:
            return {'error': 'disabled'}, 409
        names = data.get('interfaces') if isinstance(data, dict) else None
        if (not isinstance(names, list) or not all(isinstance(name, str) and name for name in names)
                or len(set(names)) != len(names)):
            return {'error': 'invalid_interfaces'}, 400
        try:
            settings = self._settings()
            if settings['dante_interfaces_fixed']:
                return {'error': 'interfaces_fixed'}, 409
            available = {nic['name'] for nic in settings['network_interfaces']
                         if nic.get('addresses')}
            if not set(names) <= available:
                return {'error': 'unknown_interface'}, 400
            result = self._request('POST', '/settings/network', {'interfaces': names})
            return self._network_settings(result), 200
        except DaemonError as error:
            return {'error': str(error)}, error.status
        except (AttributeError, KeyError, TypeError):
            return {'error': 'invalid_network_settings'}, 502
