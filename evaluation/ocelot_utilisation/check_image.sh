#!/usr/bin/env bash
# Exercise a locally built image as its declared user. Use loopback only,
# with disposable state inside the container and no host mounts.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "$#" != 1 || -z "$1" || "$1" == -* ]]; then
    echo "usage: $0 LOCAL_IMAGE" >&2
    exit 2
fi
{
    cat tests/test_ocelot_api_process.py
    cat <<'PY'

import tempfile

assert os.getuid() == 10001
with tempfile.TemporaryDirectory(dir="/var/lib/ocelot/api") as state:
    test_documented_api_process_serves_and_recovers_real_session(Path(state))
print("API request, restart and recovery passed as UID", os.getuid())
PY
} | podman run --rm --network none --pull never --entrypoint python3 -i "$1" \
    -c 'import sys; __file__ = "/app/tests/test_ocelot_api_process.py"; exec(compile(sys.stdin.read(), __file__, "exec"))'
