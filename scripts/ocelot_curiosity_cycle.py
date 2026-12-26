"""Run one service cycle with a deadline that covers daemon checkpoint saves."""
import json
import signal
from pathlib import Path

from scripts import ocelot_autonomous_curiosity as curiosity


def main() -> int:
    signal.signal(signal.SIGTERM, curiosity._handle_signal)
    signal.signal(signal.SIGINT, curiosity._handle_signal)
    config = curiosity.Config(
        state=Path(curiosity.DEFAULT_STATE).expanduser(),
        worker_state=Path(curiosity.DEFAULT_WORKER_STATE).expanduser(),
        http_timeout=10.0, once=True,
    )
    code, summary = curiosity.run_cycle(config)
    print(json.dumps(summary, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
