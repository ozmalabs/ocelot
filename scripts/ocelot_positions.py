"""Optional traceback coordinates for the isolated Python suite observer."""
import dis
from pathlib import Path
import runpy


_helpers = runpy.run_path(str(Path(__file__).with_name("ocelot_unittest.py")))
Result = _helpers["Result"]


def _position(tb):
    # tb_lasti addresses the instruction that raised, not the frame's
    # current instruction. Some builds omit end positions or columns.
    code = tb.tb_frame.f_code
    if not hasattr(code, "co_positions"):
        return None
    instructions = dis.get_instructions(code, show_caches=True)
    pos = next((item.positions for item in instructions if item.offset == tb.tb_lasti), None)
    if pos is None or None in pos or (pos.lineno, pos.col_offset) == (pos.end_lineno, pos.end_col_offset):
        return None
    return list(pos)


class Trace(_helpers["Trace"]):
    """Keep one source range per observed frame, in traceback order."""

    def __init__(self, root):
        super().__init__(root)
        self.positions = {}

    def traceback(self, exc):
        super().traceback(exc)
        tb = exc[2]
        while tb is not None:
            name = tb.tb_frame.f_code.co_filename
            if name.startswith(self.prefix):
                path = name[len(self.prefix):]
                self.positions.setdefault(path, []).append(_position(tb))
            tb = tb.tb_next

    def records(self, check):
        return [dict(row, positions=self.positions.get(row["path"], [])) for row in super().records(check)]
