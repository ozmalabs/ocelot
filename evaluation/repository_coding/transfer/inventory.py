"""Inventory a trusted upstream test module inside the disposable guest."""
import contextlib
import importlib
import io
import json
import resource
import sys
import unittest


def ids(suite):
    for obj in suite:
        if isinstance(obj, unittest.TestSuite):
            yield from ids(obj)
        else:
            yield obj.id()


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
    sys.path.insert(0, "/src")
    with contextlib.redirect_stdout(io.StringIO()):
        module = importlib.import_module(sys.argv[1])
        # A module hook can include doctests generated from the production
        # source. These would change with the candidate. Use a fixed set of
        # named, executable methods, including those inherited from mixins.
        loader = unittest.TestLoader()
        names = [name for cls in vars(module).values()
                 if isinstance(cls, type) and issubclass(cls, unittest.TestCase)
                 and cls.__module__ == module.__name__
                 for name in ids(loader.loadTestsFromTestCase(cls))]
    print(json.dumps(names))
