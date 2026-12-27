"""
Registry of special block kinds, keyed by the block's function name (the
part of params before the first '|').

A kind registers a loader that builds its block from a saved block dict;
unknown names give a plain Block. Adding a kind is a new module that
registers itself, plus one entry in KIND_MODULES.
"""

import importlib

from supsisim.block import Block

KIND_MODULES = ('supsisim.ioblock', 'supsisim.tagblock')

_loaders = {}
_imported = False


def register(func_name, loader):
    """loader(scene, item) -> Block"""
    _loaders[func_name] = loader


def _import_kinds():
    global _imported
    if not _imported:
        for m in KIND_MODULES:
            importlib.import_module(m)
        _imported = True


def plain_block(scene, item, cls=Block):
    """A block of class cls built from a saved block dict."""
    return cls(None, scene, item['name'], item['inp'], item['outp'],
               item['inset'], item['outset'], item['icon'],
               item['params'], item['help'], item['dims'], item['flip'])


def make_block(scene, item):
    """The block for a saved block dict, of its registered kind."""
    _import_kinds()
    key = item['params'].split('|')[0].strip()
    loader = _loaders.get(key)
    return loader(scene, item) if loader else plain_block(scene, item)
