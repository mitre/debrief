"""Stub for Caldera BaseObject."""
from datetime import datetime


class BaseObject:
    TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'

    def __init__(self):
        self._created = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    @property
    def created(self):
        return self._created

    @created.setter
    def created(self, value):
        self._created = value
