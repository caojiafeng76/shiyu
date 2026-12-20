"""Time process creation through offline self-test exit on a private desktop."""

import argparse
import os
import statistics
import tempfile
import time
import uuid
from pathlib import Path

import win32event
import win32process
import win32service


def measure(exe: Path) -> None:
    exe = exe.resolve(strict=True)
    name = "ShiyuBench" + uuid.uuid4().hex
    desktop = win32service.CreateDesktop(name, 0, 0x01FF, None)
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = name
    times = []
    try:
        with tempfile.TemporaryDirectory() as base:
            env = dict(os.environ, LOCALAPPDATA=base, APPDATA=base)
            for index in range(11):
                start = time.perf_counter()
                process, thread, _, _ = win32process.CreateProcess(
                    str(exe),
                    f'"{exe}" --smoke-test',
                    None,
                    None,
                    False,
                    0,
                    env,
                    base,
                    startup,
                )
                try:
                    if win32event.WaitForSingleObject(process, 20000) != 0:
                        raise TimeoutError(f"Self-test timed out for {exe}")
                    code = win32process.GetExitCodeProcess(process)
                    if code:
                        raise RuntimeError(f"Self-test failed with exit code {code}")
                finally:
                    thread.Close()
                    process.Close()
                times.append(round((time.perf_counter() - start) * 1000, 2))
                print(index, times[-1], "ms", flush=True)
        print("Median after warm-up", statistics.median(times[1:]), "ms")
    finally:
        desktop.CloseDesktop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    measure(parser.parse_args().exe)
