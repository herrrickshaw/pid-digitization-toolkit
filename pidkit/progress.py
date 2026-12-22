"""Progress bar with elapsed time and time-to-completion (stdlib only)."""
import sys, time

def hms(s):
    s = int(round(s)); return f"{s//3600:d}:{s%3600//60:02d}:{s%60:02d}"

class Progress:
    def __init__(self, total, label, out=sys.stdout, every=0.1):
        self.total, self.label, self.out, self.every = max(total, 1), label, out, every
        self.n, self.t0, self.last = 0, time.perf_counter(), -1.0
        self.tty = out.isatty()

    @property
    def elapsed(self): return time.perf_counter() - self.t0

    def step(self, note=""):
        self.n += 1
        f = self.n / self.total
        if not self.tty and f < 1 and f - self.last < self.every: return
        self.last = f
        eta = self.elapsed / self.n * (self.total - self.n)
        bar = "#" * int(24 * f) + "." * (24 - int(24 * f))
        msg = (f"{self.label:<10}[{bar}] {self.n}/{self.total} {f:4.0%} | elapsed {hms(self.elapsed)}"
               f" | left {hms(eta)} | {self.n/max(self.elapsed,1e-9):.1f}/s {note}")
        self.out.write(("\r" + msg.ljust(120) + ("\n" if f >= 1 else "")) if self.tty else msg.rstrip() + "\n")
        self.out.flush()
