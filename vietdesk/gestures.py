"""Local edge activation and release gestures, independent of the Android transport."""

import time

# Short portal near the bottom of the chosen edge: about a quarter of the screen height.
PORTAL_START = 0.70
PORTAL_SPAN = 0.25
PORTAL_MIN_START = 0.05
PORTAL_MAX_START = 1.0 - PORTAL_SPAN - 0.05
PORTAL_DELAY = 0.16


def inside_portal(y, top, bottom, start=PORTAL_START):
    height = bottom - top
    return height > 0 and top + start * height <= y <= top + (start + PORTAL_SPAN) * height


class Portal:
    def __init__(self, start=PORTAL_START, delay=PORTAL_DELAY):
        self.start = start
        self.delay = delay
        self.since = None

    def update(self, eligible, outward, now):
        if not eligible:
            self.since = None
        elif self.since is None and outward:
            self.since = now
        if self.since is not None and now - self.since >= self.delay:
            self.since = None
            return True
        return False


class Shake:
    """Recognize four substantial horizontal strokes in under half a second."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.direction = 0
        self.distance = 0
        self.strokes = 0
        self.started = 0
        self.last = 0

    def move(self, dx, dy, now=None):
        now = time.monotonic() if now is None else now
        if now - self.last > 0.20 or now - self.started > 0.50:
            self.reset()
        if not dx or abs(dx) <= abs(dy):
            return False
        direction = 1 if dx > 0 else -1
        if not self.direction:
            self.direction = direction
            self.started = now
        elif direction != self.direction:
            if self.distance >= 34:
                self.strokes += 1
            elif self.distance < 8:
                return False
            else:
                self.strokes = 0
                self.started = now
            self.direction = direction
            self.distance = 0
        self.last = now
        self.distance += abs(dx)
        if self.strokes >= 3 and self.distance >= 34:
            self.reset()
            return True
        return False
