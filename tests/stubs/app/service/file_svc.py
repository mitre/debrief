"""Stub for Caldera FileSvc: only the result files of the steps."""
import json
import os

from base64 import b64decode, b64encode


class FileSvc:
    def write_result_file(self, link_id, output, location='data/results'):
        with open(os.path.join(location, link_id), 'wb') as f:
            f.write(output.encode())

    def read_result_file(self, link_id, location='data/results'):
        with open(os.path.join(location, link_id), 'rb') as f:
            stored = f.read().decode('utf-8')
        text = b64decode(stored).decode('utf-8', errors='ignore')
        try:
            json.loads(text.replace('\r\n', '').replace('\n', ''))
            return stored
        except json.JSONDecodeError:
            return b64encode(json.dumps(dict(stdout=text, stderr='', exit_code='')).encode()).decode()
