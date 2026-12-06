"""Measure the desktop UI locally with a synthetic, disconnected profile."""

import argparse
from contextlib import ExitStack
import json
import sys
import time
import tkinter as tk
from unittest.mock import patch

from vietdesk.app import App


def benchmark(width, idle_seconds, iterations):
    metrics = {"window_width_px": width, "iterations_per_case": iterations}
    errors = []
    started = time.perf_counter()
    root = tk.Tk()

    def report_error(_kind, error, _traceback):
        errors.append(error)
        root.quit()

    root.report_callback_exception = report_error
    with ExitStack() as stack:
        stack.enter_context(patch("vietdesk.settings.read", return_value={}))
        if sys.platform == "win32":
            stack.enter_context(patch("vietdesk.tray.WindowsTray", side_effect=OSError))
        app = App(root)
        root.geometry(f"{width}x760")
        root.update_idletasks()
        metrics["tk_startup_ms"] = round((time.perf_counter() - started) * 1000, 2)

        def measure(action):
            start = time.perf_counter()
            for index in range(iterations):
                action(index)
                root.update_idletasks()
            return round((time.perf_counter() - start) * 1000 / iterations, 3)

        def move_phone(index):
            app.portal_top.set(20 + index % 40)
            app.draw_portal()

        def start_idle():
            if not app.portal_map.winfo_ismapped():
                raise RuntimeError("Cửa sổ đo chưa hiển thị bản đồ.")
            idle_wall, idle_cpu = time.perf_counter(), time.process_time()
            root.after(round(idle_seconds * 1000), finish, idle_wall, idle_cpu)

        def finish(idle_wall, idle_cpu):
            elapsed = time.perf_counter() - idle_wall
            metrics["idle_seconds"] = round(elapsed, 2)
            metrics["idle_cpu_percent_one_core"] = round(100 * (time.process_time() - idle_cpu) / elapsed, 2)
            metrics["unchanged_portal_ms"] = measure(lambda _: app.draw_portal())
            metrics["moving_portal_ms"] = measure(move_phone)
            metrics["unchanged_ui_ms"] = measure(lambda _: app._update())
            app.quit()

        root.after(120, start_idle)
        root.mainloop()
    if errors:
        raise errors[0]
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=1100)
    parser.add_argument("--idle-seconds", type=float, default=5)
    parser.add_argument("--iterations", type=int, default=150)
    args = parser.parse_args()
    if args.width < 680 or args.iterations < 1 or not 0 < args.idle_seconds < 300:
        parser.error("Cần chiều rộng >= 680, ít nhất một lượt đo và 0 < thời gian rảnh < 300 giây.")
    print(json.dumps(benchmark(args.width, args.idle_seconds, args.iterations), indent=2))
