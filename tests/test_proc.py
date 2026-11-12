import subprocess
import sys
import time

from puretech_player import proc
from puretech_player.decode import VideoDecoder
from puretech_player.policy import policy


def _closed_soon(f, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not f.closed and time.monotonic() < deadline:
        time.sleep(0.01)
    return f.closed


def test_reap_closes_the_pipe_it_was_given():
    p = proc.spawn([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
    proc.reap(p)
    assert _closed_soon(p.stdin)  # left open, it warns (an error under pytest's -W error) once collected
    assert p.wait(5) is not None


def test_a_closed_decoder_leaves_no_pipe_open():
    d = VideoDecoder(proc.find_tool("ffmpeg"), 320, 180, policy(1.0))
    d.close()
    assert _closed_soon(d.proc.stdin)
