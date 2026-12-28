import os
import fcntl

class Ledger:
    def __init__(self, path):
        "Open détaché"
        self.data = open(path, "r+b")
        self.size = 0

    def enter(self):
        fcntl.flock(self.data, fcntl.LOCK_EX)
        try:
            self.data.truncate(self.size)
        except BaseException:
            self.leave()
            raise

    def leave(self):
        fcntl.flock(self.data, fcntl.LOCK_UN)

    def patch(self, buf, pos):
        number = self.data.fileno()
        return os.pwrite(number, buf, pos)

    def put(self, block):
        return self.data.write(block)
