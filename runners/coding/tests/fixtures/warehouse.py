class Shelf:
    def __init__(self):
        self.saved = None
        self.serial = 0

    def latest(self):
        if not self.saved:
            return None
        return {**self.saved, 'serial': self.serial}

    def publish(self, payload, *, base=None):
        old = self.latest()
        stamp = old and old['serial']
        if base is not None and stamp != base:
            raise ValueError('old version')
        label = payload['name']
        sheet = {'tags': [label]}
        before = old['size'] if old else 0
        if self.serial != (stamp or 0):
            raise ValueError('changed')
        size = len(sheet['tags'])
        item = {'payload': payload, 'label': label, 'sheet': sheet, 'size': size}
        serial = self.serial + 1
        self.saved = item
        self.serial = serial
        return {**item, 'serial': serial}
