# Pure Tech Player - (C) 2025 Crisp Tech
# Licensed under the MIT License
import math
import pytest
from types import SimpleNamespace
from puretech_player import decode
from puretech_player.decode import LEAN_INPUT, audio_cmd, concat_script, fit, video_cmd, video_filter
from puretech_player.policy import atempo_chain, clamp, policy, step_speed

@pytest.mark.parametrize("speed", [0.25, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0])
def test_atempo_chain_multiplies_to_speed_within_limits(speed):
    chain = atempo_chain(speed)
    assert all(0.5 <= f <= 2.0 for f in chain)
    assert math.prod(chain) == pytest.approx(speed)

def test_atempo_chain_shapes():
    assert atempo_chain(1.0) == ()
    assert atempo_chain(0.25) == (0.5, 0.5)
    assert atempo_chain(2.0) == (2.0,)

def test_speed_range_is_clamped():
    assert clamp(0.1) == 0.25 and clamp(40) == 16.0

@pytest.mark.parametrize("speed,audio,dropping,keys", [
    (0.25, True, False, False), (1.0, True, False, False), (2.0, True, False, False),
    (3.0, False, False, False), (4.0, False, True, False), (8.0, False, True, True), (16.0, False, True, True)])
def test_policy_thresholds(speed, audio, dropping, keys):
    p = policy(speed)
    assert p.audio is audio
    assert bool(p.min_gap) is dropping
    assert p.keyframes_only is keys
    assert (p.atempo != ()) is (audio and speed != 1.0)

def test_drop_keeps_30_frames_per_second_of_screen_time():
    assert policy(4.0).min_gap == pytest.approx(4 / 30, abs=1e-6)
    assert policy(16.0).min_gap == pytest.approx(16 / 30, abs=1e-6)

def test_video_key_only_changes_at_thresholds():
    assert policy(1.0).video_key == policy(2.0).video_key == policy(3.0).video_key
    assert policy(3.0).video_key != policy(4.0).video_key
    assert policy(4.0).video_key != policy(8.0).video_key

def test_step_speed_walks_the_list():
    assert step_speed(1.0, 1) == 1.5 and step_speed(1.0, -1) == 0.5
    assert step_speed(16.0, 1) == 16.0 and step_speed(0.25, -1) == 0.25

def test_video_command_per_speed(monkeypatch):
    monkeypatch.setitem(decode._lean, "ffmpeg", LEAN_INPUT)  # an FFmpeg with dav1d
    cmd = video_cmd("ffmpeg", 640, 360, policy(1.0))
    # started idle: the file comes later as an ffconcat script on stdin, at the original timestamps
    assert cmd[cmd.index("-i") + 1] == "-" and cmd[cmd.index("-f") + 1] == "concat" and "-copyts" in cmd
    assert "-nostdin" not in cmd and "-skip_frame" not in cmd
    assert cmd[cmd.index("-fps_mode") + 1] == "passthrough" and cmd[-3:] == ["-f", "rawvideo", "pipe:1"]
    assert cmd[cmd.index("-thread_queue_size") + 1] == "1" and cmd.index("-thread_queue_size") > cmd.index("-i")
    vf = video_filter(640, 360, policy(1.0))
    assert vf.startswith("select='eq(n\\,0)+gte(t\\,0)'")       # keyframe preview, then from the in point
    assert "scale=w=640:h=360:force_original_aspect_ratio=decrease" in vf and vf.endswith("showinfo=checksum=0")
    fast = video_cmd("ffmpeg", 640, 360, policy(8.0))
    assert fast[fast.index("-skip_frame") + 1] == "nokey" and fast.index("-skip_frame") < fast.index("-i")
    assert "prev_selected_t" in video_filter(640, 360, policy(4.0))
    assert "prev_selected_t" not in vf
    assert cmd.index("-max_frame_delay") < cmd.index("-i")             # AV1 keeps one frame in flight
    assert "-filter_threads" not in cmd                                # BGRA is scaled here: keep slice threads
    yuv = video_cmd("ffmpeg", 640, 360, policy(1.0), fmt="yuv420p")
    assert yuv[yuv.index("-filter_threads") + 1] == "1" and yuv.index("-filter_threads") > yuv.index("-i")

def _ffmpeg_help(monkeypatch, text):
    """FFmpeg's answer to -h decoder=libdav1d, and the calls made for it."""
    calls = []
    def run(cmd, timeout=60):
        calls.append(cmd)
        return SimpleNamespace(stdout=text, stderr="", returncode=0)
    monkeypatch.setattr(decode.proc, "run", run)
    monkeypatch.setattr(decode, "_lean", {})
    return calls

def test_an_ffmpeg_without_dav1d_gets_no_frame_delay_option(monkeypatch):
    """gyan.dev's essentials build has no dav1d: it refused the whole command over -max_frame_delay ("Unrecognized
    option") and no video played at all."""
    calls = _ffmpeg_help(monkeypatch, "Codec 'libdav1d' is not recognized by FFmpeg.\n")
    cmd = video_cmd("ffmpeg-essentials", 640, 360, policy(1.0))
    assert "-max_frame_delay" not in cmd
    video_cmd("ffmpeg-essentials", 640, 360, policy(2.0))
    assert len(calls) == 1 and calls[0][-2:] == ["-h", "decoder=libdav1d"]  # asked once per FFmpeg

def test_an_ffmpeg_with_dav1d_keeps_one_av1_frame_in_flight(monkeypatch):
    _ffmpeg_help(monkeypatch, "Decoder libdav1d [dav1d AV1 decoder by VideoLAN]:\n  -max_frame_delay   <int> ...\n")
    cmd = video_cmd("ffmpeg-full", 640, 360, policy(1.0))
    assert cmd[cmd.index("-max_frame_delay") + 1] == "1" and cmd.index("-max_frame_delay") < cmd.index("-i")

def test_an_ffmpeg_that_wont_start_gets_no_frame_delay_option(monkeypatch):
    monkeypatch.setattr(decode, "_lean", {})
    assert "-max_frame_delay" not in video_cmd(r"C:\nowhere\ffmpeg.exe", 640, 360, policy(1.0))

def test_concat_script_quotes_and_in_point(tmp_path):
    # The decoder's script is fed to FFmpeg on stdin, which FFmpeg 8+ reads through the fd: protocol, so the
    # entry must be a file: URL (a plain path resolves to "fd:/path" and the open fails); the quote in the
    # name is still escaped the same way.
    path = tmp_path / "it's.mp4"
    assert concat_script(str(path)) == ("ffconcat version 1.0\nfile 'file://" +
                                        str(path).replace("'", "'\\''") + "'\n")
    assert concat_script(str(tmp_path / "a.mkv"), 12.5).endswith("inpoint 12.500000\n")

def test_audio_command():
    cmd = audio_cmd("ffmpeg", policy(0.25))
    assert cmd[cmd.index("-af") + 1] == "atrim=start=0,atempo=0.5,atempo=0.5"
    assert cmd[-7:] == ["-ac", "2", "-ar", "48000", "-f", "f32le", "pipe:1"]
    assert audio_cmd("ffmpeg", policy(1.0))[cmd.index("-af") + 1] == "atrim=start=0"

def test_fit_keeps_aspect_and_even_sizes():
    assert fit(1920, 1080, 1.0, 1280, 800) == (1280, 720)
    assert fit(1920, 1080, 1.0, 1000, 1000) == (1000, 562)
    assert fit(720, 576, 16 / 15, 1920, 1080) == (1440, 1080)
    assert fit(1280, 720, 1.0, 1, 1) == (2, 2)
