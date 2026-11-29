import asyncio
import concurrent.futures
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import re
import sys
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from zipfile import ZIP_DEFLATED, ZipFile

from app.simulations.provenance import runtime_versions
from app.config.models.model_application import BehaviorConfig
from app.version import RELEASE_ID


CANCELLATIONS = (KeyboardInterrupt, SystemExit, asyncio.CancelledError, concurrent.futures.CancelledError)
LOG_BYTES = 256 * 1024
LOG_BACKUPS = 3


def redact(text):
    text = re.sub(r'(?i)(?:https?://)\S+', '[URL removed]', text)
    text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[email removed]', text)
    text = re.sub(r'(?i)\b(password|passwd|token|secret|api[_-]?key|authorization)\b\s*[=:]\s*[^\n,;]+', r'\1=[removed]', text)
    text = re.sub(r'(?:[A-Za-z]:[\\/]|/|\\\\)[^\s\n"<>]+', '[path removed]', text)
    return text


def exception_details(error):
    lines = []
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        lines.append(type(error).__name__ + ' (message omitted for privacy)')
        tb = error.__traceback__
        while tb is not None:
            code = tb.tb_frame.f_code
            lines.append(f'  {Path(code.co_filename).name}:{tb.tb_lineno} in {code.co_name}')
            tb = tb.tb_next
        error = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        if error is not None:
            lines.append('Caused by / during handling of:')
    return redact('\n'.join(lines))


class PrivateFormatter(logging.Formatter):
    def format(self, record):
        text = getattr(record, 'diagnostic_event', 'Application log message omitted for privacy')
        if record.exc_info and record.exc_info[1] is not None:
            text += '\n' + exception_details(record.exc_info[1])
        stamp = datetime.fromtimestamp(record.created, timezone.utc).isoformat()
        return f'{stamp} {record.levelname} {redact(text)}'


class Diagnostics:
    def __init__(self):
        self.log_path = None
        self.handler = None
        self.reporting_dsn = BehaviorConfig().reporting_dsn
        self.last_error = ''

    def configure(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=LOG_BYTES, backupCount=LOG_BACKUPS, encoding='utf-8')
        handler.setFormatter(PrivateFormatter())
        log = logging.getLogger('goldcoin')
        if self.handler is not None:
            log.removeHandler(self.handler)
            self.handler.close()
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
        self.log_path, self.handler = path, handler
        self.event('Application started')
        self.event('Environment: ' + json.dumps(self.environment()))

    def event(self, name):
        logging.getLogger('goldcoin').info('', extra={'diagnostic_event': name})

    def capture(self, error):
        if isinstance(error, CANCELLATIONS):
            return None
        details = exception_details(error)
        self.last_error = details
        if self.handler is None:
            self.fallback(details)
        else:
            logging.getLogger('goldcoin').error('', exc_info=(type(error), error, error.__traceback__))
        return details

    def fallback(self, details):
        if self.handler is not None:
            logging.getLogger('goldcoin').error('', extra={'diagnostic_event': redact(details)})
        try:
            sys.__stderr__.write(f'GoldCoin diagnostics: {self.log_path or "logging unavailable"}\n{details}\n')
        except Exception:
            pass

    def environment(self):
        versions = dict(runtime_versions())
        for package in ('matplotlib', 'PyQt6', 'PyQt6-Qt6', 'goldcoin-gaussian', 'goldcoin-baseline'):
            try:
                versions[package] = version(package)
            except PackageNotFoundError:
                versions[package] = None
        return {'timestamp_utc': datetime.now(timezone.utc).isoformat(),
                    'os': platform.system(), 'os_release': platform.release(),
                    'architecture': platform.machine(), 'versions': versions,
                    'build': redact(os.environ.get('GOLDCOIN_BUILD', RELEASE_ID))}

    def snapshot(self):
        logs = []
        if self.log_path is not None:
            for suffix in [*(f'.{i}' for i in range(LOG_BACKUPS, 0, -1)), '']:
                path = Path(str(self.log_path) + suffix)
                if path.exists():
                    logs.append(path.read_text(encoding='utf-8', errors='replace')[-LOG_BYTES:])
        return {'environment.json': json.dumps(self.environment(), indent=2),
                'error.txt': self.last_error or 'No exception recorded.',
                'events.log': '\n'.join(logs),
                'privacy.txt': 'No datasets, configuration files, environment dumps, exception messages, source lines or local variables are collected. Review all files before sharing. Nothing is uploaded automatically.'}

    def export(self, path, files):
        with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)


diagnostics = Diagnostics()
