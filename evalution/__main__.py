"""Launch an isolated local API and produce one timestamped report."""
import argparse
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone

import httpx

from .run import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Also run market data and billable AI requests")
    args = parser.parse_args()
    out = ROOT / "evalution/runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True)
    print(out, flush=True)
    python = [sys.executable, "-B", "-m"]
    subprocess.run(python + ["evalution.backtest", "--out", out], cwd=ROOT, check=True)
    files = []
    failed = False
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = subprocess.Popen(
            python + ["uvicorn", "backend.APIs.app:app", "--fd", str(sock.fileno()),
                      "--lifespan", "off", "--no-access-log", "--log-level", "critical"],
            pass_fds=(sock.fileno(),), cwd=ROOT)
        try:
            with httpx.Client(base_url=url, trust_env=False, timeout=1) as client:
                for _ in range(120):
                    if server.poll() is not None:
                        raise RuntimeError("API exited during startup")
                    try:
                        if client.get("/health").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.25)
                else:
                    raise RuntimeError("API did not become healthy")
            suites = ["core", "market", "ai"] if args.live else ["core"]
            for suite in suites:
                run = subprocess.run(python + ["evalution.run", suite, "--url", url, "--out", out], cwd=ROOT)
                failed |= run.returncode != 0
                files.extend(out.glob(f"{suite}-*.json"))
        finally:
            server.terminate()
            server.wait()
    if len(files) != len(suites):
        raise RuntimeError("Missing suite results")
    subprocess.run(python + ["evalution.report", *files], cwd=ROOT, check=True)
    print(out / "REPORT.md")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
