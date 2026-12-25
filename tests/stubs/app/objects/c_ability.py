"""Stub for Caldera Ability."""
import uuid


class Ability:
    def __init__(self, ability_id='', tactic=None, technique_id=None, technique_name=None,
                 name=None, description=None, executors=None, privilege=None, plugin='', **kwargs):
        self.ability_id = ability_id or str(uuid.uuid4())
        self.tactic = tactic
        self.technique_id = technique_id
        self.technique_name = technique_name
        self.name = name
        self.description = description
        self.executors = executors or []
        self.privilege = privilege
        self.plugin = plugin
