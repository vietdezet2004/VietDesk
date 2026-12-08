"""Windows sensor readings from supported hardware providers."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time


_POWERSHELL_SAMPLE = r"""
$ErrorActionPreference = 'SilentlyContinue'
$data = @{cpu = @(); gpu = @(); disk = @()}
$hardware = Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Hardware
if ($hardware) {
    $sensors = Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor -Filter "SensorType='Temperature'"
    foreach ($item in $hardware) {
        $matching = $sensors | Where-Object { $_.Parent -eq $item.Identifier }
        if ($item.HardwareType -eq 'Cpu') {
            $data.cpu += @($matching | Where-Object { $_.Name -match 'CPU Package|Core \(Tctl/Tdie\)|CPU Die|Core Average' } | ForEach-Object Value)
        } elseif ($item.HardwareType -match '^Gpu') {
            $data.gpu += @($matching | Where-Object { $_.Name -eq 'GPU Core' } | ForEach-Object Value)
        } elseif ($item.HardwareType -eq 'Storage') {
            $data.disk += @($matching | Where-Object { $_.Name -eq 'Temperature' -or $_.Name -eq 'Composite Temperature' } | ForEach-Object Value)
        }
    }
}
if (-not $data.disk.Count) {
    $data.disk = @(Get-PhysicalDisk | Get-StorageReliabilityCounter | ForEach-Object Temperature)
}
ConvertTo-Json -Compress $data
"""


def _max_temperature(values):
    if not isinstance(values, list):
        return None
    supported = [x for x in values if type(x) in (float, int) and math.isfinite(x) and 0 < x <= 150]
    return round(max(supported), 1) if supported else None


def _query(argv, timeout):
    completed = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=True,
                               encoding="utf-8", errors="replace", timeout=timeout,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return completed.stdout


def _read():
    result = {}
    nvidia = shutil.which("nvidia-smi.exe")
    if nvidia:
        with suppress(OSError, subprocess.SubprocessError, ValueError):
            reply = _query([nvidia, "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                            "--format=csv,noheader,nounits"], 2)
            gpu_metrics = []
            for line in reply.splitlines()[:12]:
                values = line.split(",")
                if len(values) == 4:
                    with suppress(ValueError):
                        percent, used, total = map(int, values[:3])
                        gpu_metrics.append((percent, used, total))
                    with suppress(ValueError):
                        degrees = _max_temperature([float(values[3])])
                        if degrees is not None:
                            result["gpu_c"] = max(degrees, result.get("gpu_c", 0))
            if gpu_metrics:
                percent, used, total = max(gpu_metrics)
                if 0 <= percent <= 100 and 0 <= used <= total and total > 0:
                    result.update(gpu_percent=percent, vram_used_mib=used, vram_total_mib=total)
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with suppress(OSError, subprocess.SubprocessError, ValueError, AttributeError):
        values = json.loads(_query([str(powershell), "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL_SAMPLE], 5))
        for key in ("cpu", "gpu", "disk"):
            degrees = _max_temperature(values.get(key))
            if degrees is not None:
                label = key + "_c"
                result[label] = max(degrees, result.get(label, 0))
    return result


class HostTemperatures:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vietdesk-temperature")
        self.next_sample = 0
        self.pending = None
        self.latest = {}
        self.closed = False

    def sample(self):
        if self.closed:
            return {}
        if self.pending and self.pending.done():
            self.latest = self.pending.result()
            self.pending = None
        now = time.monotonic()
        if not self.pending and now >= self.next_sample:
            self.pending = self.pool.submit(_read)
            self.next_sample = now + 8
        return self.latest

    def close(self):
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)
