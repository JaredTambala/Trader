"""Compile admitted implementation source into transient Python modules.

Loading operates only on source already admitted by the research validation
path. The resulting module exists in memory for the current process and is not
registered in the global import system or persisted by this module.
"""

from __future__ import annotations

import types

from .bundles import PythonSourceBundle


def load_module_from_source(
    module_name: str,
    source_code: str,
    *,
    filename: str,
) -> types.ModuleType:
    """Compile source into a new transient module namespace.

    ``filename`` is retained in syntax errors and tracebacks. The module is not
    inserted into ``sys.modules``, but this helper is not a security sandbox and
    must receive source that has already passed admission policy.
    """
    module = types.ModuleType(module_name)
    code = compile(source_code, filename, "exec")
    exec(code, module.__dict__)
    return module


def load_source_bundle(bundle: PythonSourceBundle, *, filename: str) -> types.ModuleType:
    """Load plain sibling modules in a fresh private import cache for one trial.

    Imports between bundle modules are absolute sibling imports. No module is
    installed, written to disk, or left in the global module cache. A temporary
    unique module identity supports decorators such as dataclasses during exec.
    """
    import builtins
    import sys
    from uuid import uuid4

    bundle.verify_environment()
    cache: dict[str, types.ModuleType] = {}
    prefix = '_trader_bundle_' + uuid4().hex
    ordinary_import = builtins.__import__

    def import_module(name, globals=None, locals=None, fromlist=(), level=0):
        if level:
            raise ImportError('Bundle imports must use absolute sibling module names')
        if name in bundle.sources:
            return load(name)
        return ordinary_import(name, globals, locals, fromlist, level)

    def load(name):
        if name in cache:
            return cache[name]
        module = types.ModuleType(prefix + '_' + name)
        module.__dict__['__builtins__'] = {**vars(builtins), '__import__': import_module}
        cache[name] = module
        sys.modules[module.__name__] = module
        try:
            exec(compile(bundle.sources[name], filename + '/' + name + '.py', 'exec'), module.__dict__)
        finally:
            sys.modules.pop(module.__name__, None)
        return module

    return load(bundle.entry_module)
