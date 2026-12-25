"""RAS 엔진 자체 검증: python3 -m unittest test_engine (모델과 IINA 없이 돈다)"""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ras.iinaplugin"))
import engine as e  # noqa: E402

FAKE_SERVER = """import http.server, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{}')
    def log_message(self, *a): pass
http.server.HTTPServer(('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1])), H).serve_forever()
"""


class Intervals(unittest.TestCase):
    def test_next_gap(self):
        self.assertEqual(e.next_gap([], 0, 100), (0.0, 100))
        self.assertEqual(e.next_gap([(0, 30)], 10, 100), (30, 100))              # 순차
        self.assertEqual(e.next_gap([(0, 30)], 60, 100), (60, 100))              # 건너뛰기
        self.assertEqual(e.next_gap([(0, 30), (60, 100)], 70, 100), (30, 60))    # 앞쪽 빈 구간
        self.assertEqual(e.next_gap([(0, 30), (60, 80)], 40, 100), (40, 60))     # 되감기
        self.assertIsNone(e.next_gap([(0, 99.9)], 50, 100))                      # 끝
        self.assertEqual(e.next_gap([(50, 100)], 500, 100), (0.0, 50))

    def test_add_interval(self):
        self.assertEqual(e.add_interval([(0, 10), (20, 30)], 10.1, 19.9), [(0, 30)])
        self.assertEqual(e.add_interval([(20, 30)], 0, 5), [(0, 5), (20, 30)])

    def test_vad_units_and_mismatch(self):
        text = "Detected 1 speech segments:\nSpeech segment 0: start = 150.00, end = 320.00\n"
        self.assertEqual(e.parse_vad(text, 60), [(1.5, 3.2)])
        self.assertEqual(e.parse_vad("Detected 0 speech segments:\n", 60), [])
        with self.assertRaises(ValueError):
            e.parse_vad("Detected 2 speech segments:\nSpeech segment 0: start = 1.00, end = 2.00\n", 60)

    def test_group_and_hold(self):
        self.assertEqual(e.group_clips([(0, 5), (6, 9), (20, 22)], 10), [(0, 9), (20, 22)])
        self.assertEqual(e.group_clips([(0, 23)], 10), [(0, 10), (10, 20), (20, 23)])
        clips = [(0, 9), (50, 60)]
        self.assertEqual(e.hold_last(clips, 60, False), ([(0, 9)], 50 - e.PAD_BEFORE))
        self.assertEqual(e.hold_last(clips, 60, True), (clips, 60))
        self.assertEqual(e.hold_last([(40, 60)], 60, False), ([(40, 60)], 60))


class Text(unittest.TestCase):
    def test_tidy(self):
        lines = e.tidy([(1, 2, " ."), (2, 4, "after everything you did to this"), (4.1, 5, "family?"), (5, 6, "Go.")])
        self.assertEqual([t for _, _, t in lines], ["after everything you did to this family?", "Go."])
        self.assertAlmostEqual(lines[0][0], 1.9)
        long = e.tidy([(10, 20, "どうしてここに来たの。警察が探しているのよ。知っている。")])
        self.assertEqual(len(long), 3)
        self.assertAlmostEqual(long[-1][1], 20)
        self.assertEqual(e.tidy([(0, 20, "Hi")])[0][1], 5)
        self.assertEqual(len(e.tidy([(0, 1, "I'm busy with Mr."), (1, 2, "Baldwin here.")])), 1)

    def test_untrusted_text(self):
        self.assertEqual(e.clean("{\\an8}<b>hi</b>\n\n2\x00"), "(/an8)(b)hi(/b) 2")
        srt = e.to_srt([e.Cue(0, 5, "a", "가"), e.Cue(3, 3661.5, "b", "나")])
        self.assertIn("00:00:00,000 --> 00:00:03,000\n가", srt)
        self.assertIn("--> 01:01:01,500", srt)

    def test_needs_translation(self):
        self.assertFalse(e.needs_translation("여기 왜 왔어?", "korean"))
        self.assertTrue(e.needs_translation("Bermuda.", "english"))
        self.assertTrue(e.needs_translation("知っている", "japanese"))

    def test_translation_fallback(self):
        servers = mock.Mock()
        servers.chat.return_value = '{"0: one": "하나"}'
        self.assertEqual(e.translate(servers, ["one", "two"], []), ["one", "two"])
        self.assertEqual(servers.chat.call_count, 3)
        servers.chat.return_value = '{"1: two": "둘", "0: one": "하나"}'
        self.assertEqual(e.translate(servers, ["one", "two"], []), ["하나", "둘"])


class WithFiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        (self.dir / "cache").mkdir()
        for name, value in (("CACHE", self.dir / "cache"), ("LOG_FILE", open(os.devnull, "w"))):
            patch = mock.patch.object(e, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(e.LOG_FILE.close)
        self.video = self.dir / "movie.mkv"
        self.video.write_bytes(b"x" * 200000)

    def job(self, pos=0.0, track=1):
        return e.Job(str(self.video), str(self.video), track, 100.0, pos)


class Jobs(WithFiles):
    def fake(self, job, clips, on_clip=lambda: None):
        job.extract = lambda servers, start, length: b"\0\0" * int(length * e.RATE)
        job.find_speech = lambda servers, pcm, limit: clips

        def recognize(servers, pcm, offset, a, b, moved):
            on_clip()
            return [e.Cue(offset + a, offset + b, "s", "k")]
        job.recognize = recognize
        return mock.Mock(closed=False)

    def test_cache_and_key(self):
        job = self.job()
        job.commit(0, 50, [e.Cue(1, 2, "a", "가")])
        job.commit(50, 60, failed=True)
        self.assertEqual(job.gap(), (60, 100.0))
        again = self.job()
        self.assertEqual((again.cues, again.done), ([e.Cue(1, 2, "a", "가")], [(0, 50)]))
        self.assertEqual(self.job(track=2).cues, [])
        job.cache.write_text('{"cues": 3}')
        self.assertEqual(self.job().done, [])

    def test_step_moves_when_playback_jumps(self):
        job = self.job()
        servers = self.fake(job, [(0, 5), (8, 12)], lambda: setattr(job, "pos", 70.0))
        job.step(servers)
        self.assertEqual(job.done, [(0, 8)])           # 두 번째 묶음은 하지 않고 돌아온다
        self.assertEqual(job.gap()[0], 70.0)
        job.step(self.fake(job, []))
        self.assertEqual(job.done, [(0, 8), (70.0, 85.0)])

    def test_translation_is_dropped_only_when_far(self):
        job = self.job()
        servers = self.fake(job, [(0, 5)])

        def recognize(servers, pcm, offset, a, b, moved):
            job.pos = 12.0                              # 묶음 끝을 조금 지난 정도면 끝까지 한다
            self.assertFalse(moved())
            job.pos = -10.0                             # 짧은 되감기
            self.assertFalse(moved())
            job.pos = 60.0
            self.assertTrue(moved())
            raise e.Moved
        job.recognize = recognize
        job.step(servers)
        self.assertEqual((job.done, job.failed), ([], []))

    def test_step_starts_where_playback_is_now(self):
        job = self.job()
        job.pos = 20.0  # 모델을 준비하는 동안 재생이 진행됨
        job.step(self.fake(job, []))
        self.assertEqual(job.done, [(20.0, 35.0)])

    def test_failure_is_skipped_and_not_saved_beside_video(self):
        job = self.job(pos=90.0)
        servers = self.fake(job, [(0, 5)])
        job.recognize = mock.Mock(side_effect=RuntimeError("x"), __name__="recognize")
        job.step(servers)
        self.assertEqual((job.recognize.call_count, job.done), (2, []))
        self.assertIn("저장하지 않았습니다", job.finish())
        self.assertFalse((self.dir / "movie.ko.srt").exists())

    def test_finish_never_overwrites(self):
        job = self.job()
        job.commit(0, 100, [e.Cue(1, 2, "a", "가")])
        job.finish()
        target = self.dir / "movie.ko.srt"
        self.assertIn("가", target.read_text("utf-8"))
        target.write_text("mine")
        job.saved, job.worked = "", True
        self.assertIn("덮어쓰지 않았습니다", job.finish())
        self.assertEqual(target.read_text(), "mine")


    def test_saving_is_retried_and_follows_the_video(self):
        job = self.job()
        job.commit(0, 100, [e.Cue(1, 2, "a", "가")])
        self.dir.chmod(0o500)
        self.addCleanup(self.dir.chmod, 0o700)
        self.assertIn("캐시에만", job.finish())
        self.dir.chmod(0o700)
        self.assertIn("저장함", self.job().finish())
        self.assertIsNone(self.job().finish())
        self.video = self.video.rename(self.dir / "moved.mkv")
        self.assertIn("moved.ko.srt", self.job().finish())

    def test_partial_file_is_removed(self):
        job = self.job()
        job.commit(0, 100, [e.Cue(1, 2, "a", "가")])
        full = mock.MagicMock()
        full.write.side_effect = OSError(28, "full")

        def fake_open(path, mode):
            Path(path).touch()
            return full
        full.__exit__.return_value = False
        with mock.patch.object(e, "open", fake_open, create=True):
            self.assertIn("캐시에만", job.finish())
        self.assertEqual((list(self.dir.glob("*.srt")), job.saved), ([], ""))


class FakeMpv:
    """mpv IPC 서버 흉내. 속성과 자막 트랙만 다룬다"""

    def __init__(self, path, video):
        self.props = {"path": str(video), "duration": 100.0, "time-pos": 1.0,
                      "current-tracks/audio": {"ff-index": 1}, "track-list": [], "sid": False}
        self.commands, self.reject = [], None
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(str(path))
        self.listener.listen()
        self.conn = None
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        self.conn, _ = self.listener.accept()
        try:
            for line in self.conn.makefile("rb"):
                message = json.loads(line)
                name, *args = message["command"]
                data, error = None, "success"
                if name == "get_property":
                    data = self.props.get(args[0])
                else:
                    self.commands.append(name)
                    if name == self.reject:
                        error, self.reject = "error running command", None
                    tracks = self.props["track-list"]
                    if name == "sub-add" and not Path(args[0]).read_text("utf-8").strip():
                        pass                            # 진짜 mpv처럼 빈 자막은 거절한다
                    elif name == "sub-add":
                        for t in tracks:
                            t["selected"] = t["selected"] and args[1] != "select"
                        tracks.append({"type": "sub", "id": 7, "external-filename": args[0],
                                       "selected": args[1] == "select"})
                    elif name == "sub-remove":
                        tracks[:] = [t for t in tracks if t["id"] != args[0]]
                self.send({"request_id": message["request_id"], "error": error, "data": data})
        except OSError:
            pass

    def send(self, message):
        self.conn.sendall(json.dumps(message).encode() + b"\n")

    def close(self):
        self.conn.shutdown(socket.SHUT_RDWR)
        self.conn.close()
        self.listener.close()


class Playback(WithFiles):
    def setUp(self):
        super().setUp()
        self.fake = FakeMpv(self.dir / "s", self.video)
        self.addCleanup(self.fake.listener.close)
        self.servers = mock.Mock(closed=False)
        self.said = []
        patch = mock.patch.object(e, "tell", lambda kind, text: self.said.append(text))
        patch.start()
        self.addCleanup(patch.stop)
        self.engine = e.Engine(self.dir, self.servers, e.Mpv(self.dir / "s"))
        self.addCleanup(self.engine.mpv.sock.close)

    def test_reload_only_when_needed(self):
        engine, fake = self.engine, self.fake
        engine.tick()
        self.assertEqual((fake.commands, self.said), ([], ["자막 준비 중"]))
        engine.job.commit(0, 20, [e.Cue(1, 2, "a", "가")])
        engine.tick()
        self.assertEqual(fake.commands, ["sub-add"])
        engine.job.commit(20, 60)
        engine.tick()                                   # 아직 넉넉하다
        self.assertEqual(fake.commands, ["sub-add"])
        fake.props["time-pos"] = 17.0
        fake.props["track-list"][0]["selected"] = False  # 다른 자막을 고름
        engine.tick()
        self.assertEqual(fake.commands, ["sub-add"])
        fake.props["track-list"][0]["selected"] = True
        engine.tick()
        engine.tick()
        self.assertEqual(fake.commands, ["sub-add", "sub-reload"])

    def test_film_starting_without_speech(self):
        self.engine.tick()
        self.engine.job.commit(0, 15)
        self.engine.tick()
        self.engine.job.commit(15, 40, [e.Cue(20, 22, "a", "가")])
        self.engine.tick()
        self.assertEqual(len(self.fake.props["track-list"]), 1)

    def test_other_subtitle_chosen_while_preparing(self):
        self.engine.tick()
        self.engine.switched -= e.SETTLE
        self.fake.props["sid"] = 3
        self.engine.job.commit(0, 40, [e.Cue(2, 3, "a", "가")])
        self.engine.tick()
        self.assertEqual([t["selected"] for t in self.fake.props["track-list"]], [False])

    def test_rejected_reload_is_retried(self):
        engine, fake = self.engine, self.fake
        engine.tick()
        engine.job.commit(0, 20, [e.Cue(1, 2, "a", "가")])
        engine.tick()
        engine.job.commit(20, 100)
        fake.props["time-pos"], fake.reject = 18.0, "sub-reload"
        for _ in range(3):
            engine.tick()
        self.assertEqual(fake.commands, ["sub-add", "sub-reload", "sub-reload"])

    def test_missing_external_audio(self):
        self.fake.props["current-tracks/audio"] = {"ff-index": 0, "external-filename": "/nowhere/a.mka"}
        self.engine.tick()
        self.assertIsNone(self.engine.job)
        self.assertEqual(self.said, ["외부 오디오 파일을 읽을 수 없습니다"])

    def test_not_local_file(self):
        self.fake.props["path"] = "https://example.com/a.mp4"
        self.engine.tick()
        self.assertIsNone(self.engine.job)
        self.assertEqual(self.said, ["로컬 파일만 지원합니다"])

    def run_engine(self):
        result = []

        def target():
            try:
                result.append(self.engine.run())
            except EOFError:
                result.append("EOF")
        thread = threading.Thread(target=target)
        with mock.patch.object(e.Engine, "work_loop", lambda self: None):
            thread.start()
            time.sleep(0.3)
        return thread, result

    def test_stop_message_removes_track(self):
        thread, result = self.run_engine()
        self.engine.job.commit(0, 50, [e.Cue(1, 2, "a", "가")])
        time.sleep(0.8)
        self.fake.send({"event": "client-message", "args": ["ras-stop"]})
        thread.join(3)
        self.assertEqual((result, self.fake.commands), (["끔"], ["sub-add", "sub-remove"]))

    def test_eof(self):
        thread, result = self.run_engine()
        self.fake.close()
        thread.join(3)
        self.assertEqual(result, ["EOF"])

    def test_window_closed(self):
        self.fake.props["path"] = None
        with mock.patch.object(e, "IDLE_EXIT", 0.6):
            thread, result = self.run_engine()
            thread.join(4)
        self.assertEqual(result, ["창이 닫힘"])


class ServerProcesses(WithFiles):
    def test_lifecycle(self):
        command = ([sys.executable, "-c", FAKE_SERVER], "/")
        with mock.patch.object(e.Servers, "COMMANDS", {"whisper": command, "llama": command}), \
                open(self.dir / "lock", "a+") as lock:
            servers = e.Servers(self.dir, lock)
            servers.ensure()
            procs = list(servers.procs.values())
            self.assertEqual([pid for pid, _ in json.loads((self.dir / "lock").read_text())],
                             [p.pid for p in procs])
            servers.stop()
            self.assertTrue(all(p.poll() is not None for p in procs))
            servers.ensure()                              # 다음 영상에서 다시 띄울 수 있다
            servers.procs["llama"].kill()
            servers.procs["llama"].wait()
            servers.ensure()                              # 죽으면 한 번은 되살린다
            servers.procs["llama"].kill()
            servers.procs["llama"].wait()
            with self.assertRaises(e.Fatal):
                servers.ensure()
            procs = list(servers.procs.values())
            servers.stop(close=True)
            self.assertTrue(all(p.poll() is not None for p in procs))
            with self.assertRaises(e.Fatal):
                servers.ensure()

    def test_leftovers_only_ours(self):
        with subprocess.Popen(["/bin/sleep", "30"]) as proc, open(self.dir / "lock", "a+") as lock:
            self.addCleanup(proc.kill)
            for text, killed in (("Thu Jan  1 00:00:00 1970 /bin/sleep 30", False), (e.describe(proc.pid), True)):
                lock.truncate(0)
                lock.write(json.dumps([[proc.pid, text]]))
                lock.flush()
                e.kill_leftovers(lock)
                time.sleep(0.2)
                self.assertEqual(proc.poll() is not None, killed)

    def test_running_tool_is_killed(self):
        with open(self.dir / "lock", "a+") as lock:
            servers = e.Servers(self.dir, lock)
            result = []

            def target():
                try:
                    servers.run("/bin/sleep", "30")
                except RuntimeError as exc:
                    result.append(exc)
            thread = threading.Thread(target=target)
            thread.start()
            time.sleep(0.3)
            servers.stop(close=True)
            thread.join(2)
            self.assertEqual((len(result), servers.tool.poll()), (1, -9))
            with self.assertRaises(e.Fatal):
                servers.run("/bin/sleep", "30")


class Messages(unittest.TestCase):
    def test_file_name_cannot_inject_commands(self):
        with mock.patch("sys.stdout", io.StringIO()) as out:
            e.tell("MSG", "a\nSOCK /tmp/x\r\nb")
        self.assertEqual(out.getvalue().count("\n"), 1)


class Models(unittest.TestCase):
    def test_light_below_16gb(self):
        light, full = e.pick_models(17179869183), e.pick_models(17179869184)
        self.assertEqual([m.name for m in light], ["ggml-large-v3-turbo-q5_0.bin", "gemma-4-E2B-it-Q4_0.gguf"])
        self.assertEqual([m.name for m in full], ["ggml-large-v3-turbo.bin", "gemma-4-E4B-it-Q4_0.gguf"])
        self.assertIn((e.WHISPER_MODEL, e.LLM_MODEL), (light, full))

    def test_server_options(self):
        whisper, llama = (e.Servers.COMMANDS[n][0] for n in ("whisper", "llama"))
        self.assertIn("-nlp", whisper)
        self.assertEqual(llama[-4:], ["-np", "1", "-cram", "0"])


class Version(unittest.TestCase):
    def test_same_version(self):
        info = json.loads((ROOT / "ras.iinaplugin/Info.json").read_text("utf-8"))
        self.assertEqual(info["version"], (ROOT / "VERSION").read_text().strip())


if __name__ == "__main__":
    unittest.main()
