"""A tiny two-level image store. Repeated reads each cost one slot per tile."""
from shapes import check, survey


class Thumbnails:
    def __init__(self, store):
        self.store = store
        self.sizes = []

    def available(self, name):
        check(name not in self.sizes, 'already enrolled')

    def enroll(self, name, length, *, detailed=False):
        """Read a thumbnail."""
        if detailed:
            check(self.store.local, 'local image required')
            valid, _ = survey(self.store, 6)
            check(valid, 'wrong size')
        return self.decode(name, length)

    def decode(self, name, length):
        level = 1
        tile = self.store.load(level, name, length)
        level = 0
        data = self.store.load(level, name, length)
        if name.endswith("+mask"):
            mask = name.removesuffix("+mask") + ".mask"
            self.store.load(level, mask, length)
        self.sizes.append(name)
        return len(tile), data

    def show(self, cap=None):
        gather = self.store.load
        if cap is not None:
            from shapes import fits
            spare = cap

            def gather(layer, key, weight):
                nonlocal spare
                check(spare > 0, 'too many preview tiles')
                pieces = self.store.load(layer, key, weight, check_size=lambda raw:
                                         fits(raw, spare, 'too many preview tiles'))
                spare -= len(pieces)
                return pieces

        return gather(1, 'preview', 3)
