"""Stub for Caldera Adversary."""
import uuid

DEFAULT_OBJECTIVE_ID = '495a9828-cab1-44dd-a0ca-66e58177d8cc'  # the objective that Caldera gives when none is asked for


class Adversary:
    def __init__(self, adversary_id='', name='', description='', atomic_ordering=None,
                 objective=DEFAULT_OBJECTIVE_ID, plugin='', **kwargs):
        self.adversary_id = adversary_id or str(uuid.uuid4())
        self.name = name
        self.description = description
        self.atomic_ordering = atomic_ordering or {}
        self.objective = objective
        self.plugin = plugin
