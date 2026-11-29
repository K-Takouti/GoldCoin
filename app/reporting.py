from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from uuid import uuid4

import certifi
import sentry_sdk
from sentry_sdk.transport import Transport
import urllib3


class ReportDeliveryError(Exception):
    pass


class ReportTransport(Transport):
    def capture_envelope(self, envelope):
        auth = self.parsed_dsn.to_auth()
        if self.parsed_dsn.scheme != 'https':
            raise ReportDeliveryError('The reporting address must use HTTPS.')
        with urllib3.PoolManager(ca_certs=certifi.where()) as pool:
            try:
                response = pool.request(
                    'POST', auth.get_api_url(), body=envelope.serialize(),
                    headers={'Content-Type': 'application/x-sentry-envelope',
                             'X-Sentry-Auth': auth.to_header()},
                    timeout=urllib3.Timeout(connect=5, read=15), retries=False, redirect=False,
                )
            except urllib3.exceptions.HTTPError as error:
                raise ReportDeliveryError(
                    'Delivery could not be confirmed. Check your connection. '
                    'Retrying may create a duplicate if the first report arrived.') from error
        if response.status == 429:
            raise ReportDeliveryError('The reporting service is at its limit. Please try again later or save a ZIP.')
        if not 200 <= response.status < 300:
            raise ReportDeliveryError(f'The reporting service did not accept the report (HTTP {response.status}). Save a ZIP or try again later.')


def reviewed_exception(text):
    values = []
    for line in text.splitlines():
        header = re.fullmatch(r'(\w+) \(message omitted for privacy\)', line.strip())
        frame = re.fullmatch(r'\s+(.+):(\d+) in (.+)', line)
        if header:
            values.append({'type': header[1], 'value': 'Message omitted for privacy',
                           'stacktrace': {'frames': []}})
        elif frame and values:
            values[-1]['stacktrace']['frames'].append({
                'filename': frame[1], 'lineno': int(frame[2]), 'function': frame[3],
            })
    return {'values': list(reversed(values))} if values else None


def send_report(dsn, files):
    if not dsn:
        raise ReportDeliveryError('No reporting address is configured. You can still save a ZIP.')
    if len(json.dumps(files).encode('utf-8')) > 200_000:
        raise ReportDeliveryError('This report is too large to send. Shorten the events tab or save a ZIP.')
    report_id = uuid4().hex
    event = {
        'event_id': report_id,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'platform': 'python',
        'level': 'error',
        'message': 'GoldCoin problem report',
        'fingerprint': [report_id],
        'extra': {'reviewed_report': dict(files)},
    }
    exception = reviewed_exception(files.get('error.txt', ''))
    if exception is not None:
        event['exception'] = exception
        event['message'] = exception['values'][-1]['type']
    with sentry_sdk.Client(
        dsn=dsn, transport=ReportTransport,
        default_integrations=False, auto_enabling_integrations=False,
        auto_session_tracking=False, traces_sample_rate=0,
        profiles_sample_rate=0, enable_logs=False, spotlight=False,
        data_collection={"user_info": False, "http_bodies": [],
                         "stack_frame_variables": False, "frame_context_lines": 0},
        include_local_variables=False, send_client_reports=False,
        server_name='', before_send=lambda prepared, hint: deepcopy(event),
    ) as client:
        if client.capture_event(deepcopy(event)) is None:
            raise ReportDeliveryError('The report was not sent. You can save a ZIP instead.')
    return report_id
