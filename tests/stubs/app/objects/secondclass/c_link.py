"""Stub for Caldera Link."""
import base64

from datetime import datetime

from app.utility.base_object import BaseObject


class Link(BaseObject):
    def __init__(self, command='', plaintext_command='', paw='', ability=None,
                 executor=None, **kwargs):
        super().__init__()
        self.command = command
        self.command_hash = None
        self.plaintext_command = plaintext_command
        self.paw = paw
        self.ability = ability
        self.executor = executor
        self.status = kwargs.get('status', -3)
        self.host = kwargs.get('host')
        self.pid = None
        self.decide = kwargs.get('decide', datetime.now())
        self.collect = kwargs.get('collect', None)
        self.finish = kwargs.get('finish')
        self.agent_reported_time = kwargs.get('agent_reported_time')
        self.id = kwargs.get('id', '')
        self.cleanup = kwargs.get('cleanup', 0)
        self.facts = kwargs.get('facts', [])
        self.output = False

    @property
    def unique(self):
        return self.id

    @staticmethod
    def decode_bytes(encoded_cmd, strip_newlines=True):
        decoded = base64.b64decode(encoded_cmd).decode('utf-8', errors='ignore')
        return decoded.replace('\r\n', '').replace('\n', '') if strip_newlines else decoded
