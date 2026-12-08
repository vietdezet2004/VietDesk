"""Read aggregate host counters only while the companion requests samples."""

import threading
import time

import psutil

from .host_temperatures import HostTemperatures


class HostMetrics:
    def __init__(self):
        self.previous = None
        self.latest = None
        self.lock = threading.Lock()
        self.temperatures = HostTemperatures()

    def sample(self):
        with self.lock:
            return self._sample()

    def _sample(self):
        now = time.monotonic()
        if self.previous and now - self.previous[0] < 0.9:
            return self.latest
        cpu = psutil.cpu_times()
        memory = psutil.virtual_memory()
        disk = psutil.disk_io_counters()
        net = psutil.net_io_counters()
        counters = (sum(cpu), cpu.idle, disk.read_bytes if disk else None,
                    disk.write_bytes if disk else None, net.bytes_recv if net else None,
                    net.bytes_sent if net else None)
        result = {"at": int(time.time()), "ram_used": memory.total - memory.available,
                  "ram_total": memory.total}
        result.update(self.temperatures.sample())
        if self.previous:
            before, values = self.previous
            elapsed = now - before
            total = counters[0] - values[0]
            if total > 0:
                idle = counters[1] - values[1]
                result["cpu_percent"] = round(max(0, min(100, (1 - idle / total) * 100)), 1)
            for name, new, old in zip(("disk_read", "disk_write", "net_in", "net_out"), counters[2:], values[2:]):
                if new is not None and old is not None and new >= old:
                    result[name] = round((new - old) / elapsed)
        self.previous = now, counters
        self.latest = result
        return result

    def close(self):
        with self.lock:
            self.temperatures.close()
