"""What goes wrong in real recordings and real rooms: a damaged chunk in a day folder, a file nothing can read, a pause
with the sound buffer full, closing from a callback, a sound engine the caller owns."""

import os
import time

from conftest import make_clip
from test_clock import FakeReader, chunks, engine

from puretech_player import NullPresenter, Player
from puretech_player.audio import AudioFeed
from puretech_player.decode import RATE
from puretech_player.policy import policy


def _wait(cond, seconds=15.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_a_damaged_chunk_in_a_day_is_skipped_and_the_rest_plays(tmp_path):
    day = tmp_path / "2025-03-04"
    make_clip(str(day / "14-02-00.mp4"), 2, audio=False)
    (day / "14-02-02.mp4").write_bytes(os.urandom(4000))  # not a video at all
    make_clip(str(day / "14-02-04.mp4"), 2, audio=False)
    p = Player(str(tmp_path), presenter=NullPresenter(), audio=False)
    states = []
    p.on_state = lambda s, info: states.append(s)
    try:
        p.play()
        assert _wait(lambda: p.state == "ended"), states
        assert p.stats["shown"] >= 110  # both good chunks (2 s at 30 fps each), not just the first
        assert "error" not in states and p._thread.is_alive()
    finally:
        p.close()


def test_a_file_nothing_can_read_says_error_with_the_reason(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(os.urandom(5000))
    p = Player(str(bad), presenter=NullPresenter(), audio=False)
    told = []
    p.on_state = lambda s, info: told.append((s, info))
    try:
        assert _wait(lambda: p.state in ("ended", "error"))
        p.play()
        assert _wait(lambda: p.state == "error"), told
        assert told[-1][0] == "error" and "could not read" in told[-1][1]["message"]
        assert p._thread.is_alive()  # still answers: close() below ends it
    finally:
        p.close()
    assert not p._thread.is_alive()


def test_resume_after_a_pause_with_a_full_buffer_starts_the_sound_again():
    eng, dev = engine()
    feed = AudioFeed(chunks((0, 60)), 0, 0.0, policy(1.0), "ffmpeg", opener=lambda c, off: FakeReader(int(60 * RATE)))
    eng.play(feed, 0.0, 1.0)
    eng.pump()
    assert dev.free_frames() == 0 and dev.starts == 1  # full, playing
    eng.pause()
    eng.pump()
    eng.resume()
    for _ in range(3):
        eng.pump()
    assert dev.starts == 2 and eng._running  # a stopped device never drains: it must be started, room or not


def test_close_from_a_callback_and_a_sound_engine_the_caller_owns(tmp_path):
    clip = tmp_path / "a.mp4"
    make_clip(str(clip), 1, audio=False)
    eng, _dev = engine()
    closed = []
    eng.close = lambda: closed.append(1)
    p = Player(str(clip), presenter=NullPresenter(), audio=True, audio_engine=eng)
    errors = []

    def on_state(state, info):
        if state == "ended":
            try:
                p.close()  # from the render thread itself
            except Exception as e:  # noqa: BLE001
                errors.append(e)
    p.on_state = on_state
    p.play()
    assert _wait(lambda: not p._thread.is_alive())
    assert errors == [] and closed == []  # the caller's engine is left for the caller to close


def test_ffmpeg_that_cant_start_leaves_no_pipes_open(tmp_path):
    import pytest

    from puretech_player.decode import VideoDecoder
    pol = policy(1.0)

    def open_fds():  # on Windows: how many of the first 512 C-runtime descriptors are open
        n = 0
        for fd in range(3, 512):
            try:
                os.fstat(fd)
                n += 1
            except OSError:
                pass
        return n
    before = open_fds()
    for _ in range(10):
        with pytest.raises(OSError):
            VideoDecoder(str(tmp_path / "no-ffmpeg.exe"), 320, 180, pol)
    assert open_fds() == before


def test_a_failure_while_drawing_says_error_and_still_closes(tmp_path):
    """Anything that fails on the render thread (a Direct3D call that runs out of memory, say) is reported as the
    error state, never a silent stop, and close() still works."""
    clip = tmp_path / "a.mp4"
    make_clip(str(clip), 1, audio=False)

    class Broken(NullPresenter):
        def present(self, frame):
            raise OSError("the device was removed")
    p = Player(str(clip), presenter=Broken(), audio=False)
    told = []
    p.on_state = lambda s, info: told.append((s, info))
    p.play()
    assert _wait(lambda: p.state == "error"), told
    assert "device was removed" in told[-1][1]["message"] and p._thread.is_alive()
    p.close()
    assert not p._thread.is_alive()
