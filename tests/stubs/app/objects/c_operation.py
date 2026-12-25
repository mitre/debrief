"""Stub for Caldera Operation."""
import uuid

from app.utility.base_object import BaseObject


class Operation(BaseObject):
    def __init__(self, name='', agents=None, adversary=None, id='', jitter='2/8', obfuscator='plain-text',
                 group=None, **kwargs):
        super().__init__()
        self.name = name
        self.agents = agents or []
        self.adversary = adversary
        self.chain = []
        self.id = id or str(uuid.uuid4())
        self._state = 'finished'
        self.start = None
        self.finish = None
        self.last_ran = None
        self.jitter = jitter
        self.obfuscator = obfuscator
        self.group = group
        self.source = None
        self.planner = None
        self.objective = None

    @property
    def state(self):
        return self._state

    @state.setter
    def state(self, value):
        self._state = value

    @property
    def display(self):
        return {'name': self.name}

    def set_start_details(self):
        pass
