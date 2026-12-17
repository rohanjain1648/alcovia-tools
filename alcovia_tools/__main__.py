"""Start the service: python -m alcovia_tools [--host HOST] [--port PORT]"""

import argparse
import os
from pathlib import Path

from .clock import iso
from .server import ToolServer
from .store import Store

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Alcovia assistant tool service")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    options = parser.parse_args()

    store = Store(ROOT / "data", ROOT / "actions_log.jsonl")
    server = ToolServer((options.host, options.port), store)
    print(f"Alcovia tools on http://localhost:{options.port} (now = {iso(store.data.now)}, "
          f"{len(store.actions)} logged actions replayed)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
