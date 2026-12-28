from contextlib import contextmanager
from .ledger import Ledger

class Store:
    def __init__(self, path):
        self.sink = Ledger(path)

    @contextmanager
    def batch(self, reason=None):
        if self.sink:
            self.sink.enter()
        try:
            yield self.sink
        finally:
            if self.sink:
                self.sink.leave()
