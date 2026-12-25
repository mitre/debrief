"""Stub for Caldera Agent."""
import uuid

from datetime import datetime


class Agent:
    def __init__(self, sleep_min=30, sleep_max=60, watchdog=0, platform='unknown', host='unknown',
                 username='unknown', architecture='unknown', group='red', location='unknown', pid=0, ppid=0,
                 executors=None, privilege='User', exe_name='unknown', contact='unknown', paw='',
                 origin_link_id='', **kwargs):
        self.sleep_min = sleep_min
        self.sleep_max = sleep_max
        self.watchdog = watchdog
        self.platform = platform
        self.host = host
        self.username = username
        self.architecture = architecture
        self.group = group
        self.location = location
        self.pid = pid
        self.ppid = ppid
        self.executors = executors or []
        self.privilege = privilege
        self.exe_name = exe_name
        self.contact = self.pending_contact = contact
        self.server = self.upstream_dest = '://None:None'  # what Caldera makes of an address that is left out
        self.paw = paw or str(uuid.uuid4())
        self.created = datetime.now()
        self.origin_link_id = origin_link_id

    @property
    def unique(self):
        return self.paw

    @property
    def display(self):
        shown = {name: value for name, value in vars(self).items() if value is None or isinstance(value, (str, int))}
        return {name: '' if value is None else value for name, value in shown.items()}

    @property
    def display_name(self):
        return f'{self.host}${self.username}'
