"""Runs one sample site and ends with the kit, even when the kit's console is closed or killed."""
import os
import runpy
import sys
import threading


def follow():
    sys.stdin.buffer.read()     # Returns only when the kit is gone or closes the pipe.
    os._exit(0)


if __name__ == "__main__":
    threading.Thread(target=follow, daemon=True).start()
    sys.path[0] = os.getcwd()
    runpy.run_path("server.py", run_name="__main__")
