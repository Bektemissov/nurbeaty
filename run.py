"""Start NurBeauty:  python3 run.py   (then open http://127.0.0.1:8000)

Options:
  --host 0.0.0.0   let a phone on the same Wi-Fi open the shop
  --port 8000      change the port
  --db FILE        use another database file (it is created from the seed data on first run)
  --reset          delete the live database and start again from the seed data
"""

import argparse
import socket
from pathlib import Path

from nurbeauty.db import DEFAULT_DB, open_database
from nurbeauty.web import make_server


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "your-computer-ip"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    if args.reset:
        for suffix in ("", "-wal", "-shm", "-journal"):
            Path(str(args.db) + suffix).unlink(missing_ok=True)
    open_database(args.db).close()
    server = make_server(args.db, args.host, args.port)
    print(f"NurBeauty is running: http://127.0.0.1:{args.port}")
    if args.host in ("0.0.0.0", ""):
        print(f"On your phone (same Wi-Fi): http://{lan_address()}:{args.port}")
    print("Demo logins: customer/customer123, staff/staff123, manager/manager123.  Stop with Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
