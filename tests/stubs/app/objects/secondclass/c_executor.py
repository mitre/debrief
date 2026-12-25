"""Stub for Caldera Executor."""


class Executor:
    def __init__(self, name='', platform='', command=None, code=None, language=None, build_target=None, **kwargs):
        self.name = name
        self.platform = platform
        self.command = command
        self.code = code
        self.language = language
        self.build_target = build_target
