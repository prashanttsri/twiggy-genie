"""Start an isolated instance, run integration tests and evaluate all fixtures."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


def main():
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = dict(
            os.environ,
            TWIGGY_DB=str(Path(directory) / "test.sqlite"),
            TWIGGY_INTERNAL_URL=base,
        )
        env.pop("TWIGGY_MODEL_URL", None)
        with open(Path(directory) / "server.log", "w") as log:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "api:app", "--port", str(port)],
                env=env,
                stdout=log,
                stderr=log,
            )
            try:
                with httpx.Client() as http:
                    for _ in range(100):
                        if server.poll() is not None:
                            raise RuntimeError("Server exited during startup")
                        try:
                            if http.get(base, timeout=1).status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        time.sleep(0.15)
                    else:
                        raise RuntimeError("Server startup timed out")
                subprocess.run(
                    [sys.executable, "-m", "unittest", "test_contract", "test_domain"],
                    env=env,
                    check=True,
                )
                subprocess.run([sys.executable, "evaluate.py"], env=env, check=True)
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    main()
