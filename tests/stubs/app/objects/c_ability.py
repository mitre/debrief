"""Stub for Caldera Ability."""

class Ability:
    def __init__(self, ability_id='', tactic=None, technique_id=None, technique_name=None,
                 name=None, description=None, executors=None, **kwargs):
        self.ability_id = ability_id
        self.tactic = tactic
        self.technique_id = technique_id
        self.technique_name = technique_name
        self.name = name
        self.description = description
        self.executors = executors or []
