"""Launch a separate synthetic GUI for offline Windows UI Automation only."""

import sys
import tempfile
from pathlib import Path

from local_relay import Relay
from main import Home, application


def main():
    app = application()
    server = Relay() if "--host" in sys.argv else None
    h = Home(Path(tempfile.mkdtemp(prefix="bd-local-check-")), False, True)
    h.setWindowTitle("彼端 · 窗边 · 隔离测试")
    h.relay.setText(server.url if server else "http://127.0.0.1:1")
    h.launch.setEnabled(False)
    h.show()
    try:
        return app.exec()
    finally:
        if server:
            server.close()


if __name__ == "__main__":
    sys.exit(main())
