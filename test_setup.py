"""설치/제거 스크립트 자체 검증 (INS). 임시 HOME과 가짜 명령으로 돌아 실제 설정, 도구, 모델을 건드리지 않는다"""

import io
import os
import pty
import re
import select
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETUP = ROOT / "setup.sh"
PLUGIN = ROOT / "ras.iinaplugin"
sys.path.insert(0, str(PLUGIN))
import engine  # noqa: E402

TABLE = {n: (int(size), sha) for n, size, sha in
         re.findall(r"^(\S+\.(?:bin|gguf)) (\d+) ([0-9a-f]{64}) \S+", SETUP.read_text("utf-8"), re.M)}
SMALL = "ggml-silero-v6.2.0.bin"
WHISPER = "ggml-large-v3-turbo.bin"
BIG = "gemma-4-E4B-it-Q4_0.gguf"
FULL = {SMALL, WHISPER, BIG}
LIGHT = set(TABLE) - {WHISPER, BIG}
ENABLED = "PluginEnabled.io.github.saibi.ras"

# 가짜 명령 하나가 이름에 따라 다르게 군다. 모르는 인수를 받으면 97로 실패한다
FAKE = r"""#!%s
import os, sys
from pathlib import Path
base, name, args = Path(os.environ["FAKE"]), Path(sys.argv[0]).name, sys.argv[1:]
with open(base / "calls", "a") as f:
    f.write(" ".join([name, *args]) + "\n")
def setting(key, default):
    path = base / key
    return path.read_text() if path.exists() else default
def tool(path, text="#!/bin/sh\necho ' -rea, --reasoning -nlp, --no-language-probabilities'\n"):
    path.write_text(text); path.chmod(0o755)
if name == "uname" and args == ["-m"]:
    print(setting("arch", "arm64"))
elif name == "sysctl" and args == ["-n", "hw.memsize"]:
    print(setting("memory", "17179869184"))
elif name == "sw_vers" and args == ["-productVersion"]:
    print(setting("macos", "15.0"))
elif name == "df" and args[0] == "-Pk":
    print("Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 1 1", setting("free", "99999999"), "1%% /")
elif name == "pgrep" and args == ["-x", "IINA"]:
    sys.exit(int(setting("pgrep", "1")))
elif name == "defaults" and args[0] == "read" and args[-1] == "CFBundleShortVersionString":
    print(setting("iina", "1.5.1"))
elif name == "defaults" and args[1:3] == ["com.colliderli.iina", "PluginEnabled.io.github.saibi.ras"]:
    enabled = base / "enabled"
    if args[0] == "read":
        sys.exit(0 if enabled.exists() else 1)
    if (base / "defaults-fails").exists():
        sys.exit(1)
    if args[0] == "write" and args[3:] == ["-bool", "true"]:
        enabled.touch()
    elif args[0] == "delete":
        enabled.unlink()
    else:
        sys.exit(97)
elif name == "openssl" and args[:2] == ["dgst", "-sha256"]:
    path = Path(args[2])
    with open(path, "rb") as f:
        bad = f.read(3) == b"BAD"
    print("SHA256(%%s)= %%s" %% (path, "0" * 64 if bad else setting("sha-" + path.name.replace(".my_vp.part", ""), "")))
elif name == "brew" and args[0] == "install":
    if sys.stdin.read():
        sys.exit(97)
    if (base / "late-model").exists():  # 설치하는 동안 다른 프로그램이 만든 모델
        late = Path(setting("late-model", ""))
        late.parent.mkdir(parents=True, exist_ok=True)
        late.write_bytes(b"BAD")
    bins = {"whisper.cpp": ["whisper-server", "whisper-vad-speech-segments"], "llama.cpp": ["llama-server"], "python": ["python3"]}
    for formula in args[1:]:
        for b in bins.get(formula, [formula]):
            if b != setting("brew-skips", ""):
                tool(Path(sys.argv[0]).parent / b)
elif name == "curl" and args[-1].endswith("main.tar.gz"):
    if not (base / "tar").exists():
        sys.exit(22)
    sys.stdout.buffer.write((base / "tar").read_bytes())
elif name == "curl" and args[-1].startswith("https://huggingface.co/"):
    if "-C" in args and (base / "no-resume").exists():
        sys.exit(33)
    out, model = Path(args[args.index("-o") + 1]), args[-1].rsplit("/", 1)[1]
    size = int(setting("size-" + model, ""))
    if "-C" in args and args[args.index("-C") + 1] != "-":
        sys.exit(97)
    with open(out, "ab" if "-C" in args else "wb"):
        pass
    if (base / "slow").exists():
        import time
        time.sleep(4)
    if (base / "offline").exists():
        os.truncate(out, 1000); sys.exit(56)
    if (base / "corrupt").exists():
        out.write_bytes(b"BAD")
    os.truncate(out, size)  # 앞부분은 그대로 두고 크기만 맞춘다 (빈 곳은 디스크를 쓰지 않는다)
elif name == "perl":  # 엔진 잠금(8번)만 바로 실패시켜 10초를 기다리지 않는다
    if args[2] == "8":
        sys.exit(1)
    os.execv("/usr/bin/perl", ["perl", *args])
elif name == "mv":
    if args[-2].endswith("/new"):
        sys.exit(1)
    os.execv("/bin/mv", ["mv", *args])
else:
    sys.exit(97)
""" % sys.executable


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.home, self.fake, self.root = base / "home dir", base / "fake", base / "root"
        self.bin = self.root / "opt/homebrew/bin"
        for path in (self.home, self.fake / "bin", self.bin, self.root / "Applications/IINA.app"):
            path.mkdir(parents=True)
        self.stub("uname", "sysctl", "sw_vers", "df", "pgrep", "defaults", "openssl", "curl")
        self.stub("brew", folder=self.bin)
        for name, (size, sha) in TABLE.items():
            self.set("sha-" + name, sha)
            self.set("size-" + name, str(size))
        self.plugins = self.home / "Library/Application Support/com.colliderli.iina/plugins"
        self.dest = self.plugins / "io.github.saibi.ras.iinaplugin"
        self.models = self.home / ".cache/whisper-cpp/models"
        self.env = {"HOME": str(self.home), "PATH": f"{self.fake}/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "en_US.UTF-8",
                    "FAKE": str(self.fake), "MY_VP_TEST_ROOT": str(self.root), "TMPDIR": str(base)}

    def stub(self, *names, folder=None):
        for name in names:
            path = (folder or self.fake / "bin") / name
            path.write_text(FAKE)
            path.chmod(0o755)

    def set(self, key, text=""):
        (self.fake / key).write_text(text)

    def put(self, path, text="x"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def model(self, name, size=None, suffix="", text=""):
        path = self.put(self.models / (name + suffix), text)
        os.truncate(path, TABLE[name][0] if size is None else size)
        return path

    def calls(self, start=""):
        path = self.fake / "calls"
        return [c for c in (path.read_text().splitlines() if path.exists() else []) if c.startswith(start)]

    def run_setup(self, *args, ok=True, stdin=None):
        """터미널 없이 실행한다. stdin을 주면 curl | bash처럼 스크립트를 stdin으로 넣는다"""
        command = ["/bin/bash", "-s", *args] if stdin else ["/bin/bash", str(SETUP), *args]
        result = subprocess.run(command, env=self.env, cwd=self.home, input=stdin or "", text=True, encoding="utf-8",
                                capture_output=True, timeout=60, start_new_session=True)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, output)
        self.assertNotIn("unbound variable", output)
        return output

    def tree(self):
        return sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))


class Install(Case):
    def test_models_match_engine(self):
        for memory, names in ((8589934592, LIGHT), (17179869183, LIGHT), (17179869184, FULL)):
            with self.subTest(memory):
                self.set("memory", str(memory))
                self.assertEqual("가벼운 모델" in self.run_setup("install"), names == LIGHT)
                self.assertEqual({p.name for p in self.models.iterdir()}, names)
                self.assertEqual({m.name for m in (engine.VAD_MODEL, *engine.pick_models(memory))}, names)
                for name in names:
                    (self.models / name).unlink()

    def test_light_disk_space(self):
        self.set("memory", "8589934592")
        self.set("free", "5289460")  # 가벼운 모델 합계 + 2GB보다 1KB 모자람
        self.assertIn("디스크 공간", self.run_setup("install", ok=False))
        self.assertEqual(self.tree(), [])
        self.set("free", "5289461")
        self.run_setup("install")

    def test_usage(self):
        for args in ((), ("remove",), ("uninstall", "--help")):
            self.assertIn("사용법", self.run_setup(*args, ok=False))
        self.assertEqual(self.calls(), [])

    def test_only_one_at_a_time(self):
        self.set("slow")
        first = subprocess.Popen(["/bin/bash", str(SETUP), "install"], env=self.env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            deadline = time.monotonic() + 20
            while not self.calls("curl") and time.monotonic() < deadline:
                time.sleep(0.05)
            for command in ("install", "uninstall"):
                self.assertIn("진행 중", self.run_setup(command, ok=False))
            (self.fake / "slow").unlink()
            self.assertEqual(first.wait(timeout=30), 0)
        finally:
            first.kill()
            first.wait()
        self.assertTrue((self.fake.parent / "my_vp-setup.lock").exists())
        self.run_setup("install")  # 파일은 남아도 잠금은 풀렸다

    def test_refuses_without_changes(self):
        cases = {"arch": ("x86_64", "Apple Silicon"), "iina": ("1.4.4", "1.5"),
                 "free": ("8023679", "디스크 공간")}  # 모델 합계 + 2GB보다 1KB 모자람
        for key, (value, message) in cases.items():
            with self.subTest(key):
                self.set(key, value)
                self.assertIn(message, self.run_setup("install", ok=False))
                self.assertEqual(self.tree(), [])
                (self.fake / key).unlink()
        self.set("free", "8023680")
        self.run_setup("install")

    def test_refuses_without_brew_or_iina(self):
        (self.root / "Applications/IINA.app").rmdir()
        self.assertIn("IINA가 필요", self.run_setup("install", ok=False))
        (self.bin / "brew").unlink()
        self.assertIn("Homebrew가 필요", self.run_setup("install", ok=False))
        self.assertEqual(self.tree(), [])

    def test_keeps_unknown_model(self):
        path = self.model(SMALL, text="BAD")
        self.assertIn(str(path), self.run_setup("install", ok=False))
        self.assertEqual(path.read_bytes()[:3], b"BAD")
        self.assertEqual(self.calls("brew") + self.calls("curl"), [])

    def test_model_appearing_later_is_verified(self):
        path = self.models / BIG
        self.set("late-model", str(path))
        self.assertIn(str(path), self.run_setup("install", ok=False))
        self.assertEqual(path.read_bytes(), b"BAD")
        self.assertFalse(self.dest.exists())

    def test_install_then_update(self):
        output = self.run_setup("install")
        self.assertIn("설치했습니다", output)
        self.assertEqual(self.calls("brew"), ["brew install ffmpeg whisper.cpp llama.cpp python"])
        self.assertEqual({p.name: p.stat().st_size for p in self.models.iterdir()}, {n: TABLE[n][0] for n in FULL})
        self.assertEqual(self.calls("defaults write"), [f"defaults write com.colliderli.iina {ENABLED} -bool true"])
        self.assertFalse(self.dest.is_symlink())

        (self.fake / "calls").unlink()
        (self.dest / "main.js").write_text("old")
        self.put(self.dest / "gone.js")
        self.run_setup("install")
        self.assertEqual(self.calls("brew") + self.calls("curl"), [])
        self.assertEqual([p.name for p in self.plugins.iterdir()], [self.dest.name])
        for name in ("Info.json", "main.js", "engine.py"):
            self.assertEqual((self.dest / name).read_bytes(), (PLUGIN / name).read_bytes())
        self.assertEqual(len(list(self.dest.iterdir())), 3)

    def test_old_tools_are_upgraded(self):
        self.run_setup("install")
        for tool, formula in (("llama-server", "llama.cpp"), ("whisper-server", "whisper.cpp")):
            (self.bin / tool).write_text("#!/bin/sh\nyes old | head -n 100000\n")
            self.run_setup("install")
            self.assertEqual(self.calls("brew")[-1], "brew install " + formula)

    def test_tool_still_missing(self):
        self.set("brew-skips", "whisper-vad-speech-segments")
        self.assertIn("whisper.cpp", self.run_setup("install", ok=False))
        self.assertFalse(self.dest.exists())

    def test_resume(self):
        part = self.model(BIG, size=10, suffix=".my_vp.part", text="first")
        self.run_setup("install")
        self.assertFalse(part.exists())
        with open(self.models / BIG, "rb") as f:
            self.assertEqual(f.read(5), b"first")  # 받은 부분을 버리지 않았다
        self.assertTrue(all(" -C - " in c for c in self.calls("curl")))

    def test_part_states(self):
        outside = self.put(self.home / "outside", "keep")
        self.models.mkdir(parents=True)
        (self.models / (SMALL + ".my_vp.part")).symlink_to(outside)
        self.model(BIG, size=TABLE[BIG][0] + 1, suffix=".my_vp.part", text="BAD")  # 너무 큼: 버리고 새로
        self.model(WHISPER, suffix=".my_vp.part")                                  # 다 받음: 받지 않고 확인만
        self.run_setup("install")
        self.assertEqual(outside.read_text(), "keep")
        self.assertFalse((self.models / SMALL).is_symlink())
        self.assertEqual(len(self.calls("curl")), 2)

    def test_resume_refused(self):
        self.model(SMALL, size=10, suffix=".my_vp.part", text="BAD")
        self.set("no-resume")
        self.run_setup("install")
        self.assertEqual(FULL, {p.name for p in self.models.iterdir()})
        self.assertEqual([" -C - " in c for c in self.calls("curl")], [True, False] * 3)

    def test_download_failures(self):
        self.set("offline")
        self.assertIn("이어서", self.run_setup("install", ok=False))
        self.assertEqual([p.name for p in self.models.iterdir()], [SMALL + ".my_vp.part"])
        (self.fake / "offline").unlink()
        self.set("corrupt")
        self.assertIn("예상과 달라", self.run_setup("install", ok=False))
        self.assertEqual(list(self.models.iterdir()), [])
        self.assertFalse(self.dest.exists())

    def test_failed_swap_keeps_old_plugin(self):
        self.put(self.dest / "main.js", "old")
        self.stub("mv")
        self.run_setup("install", ok=False)
        self.assertEqual((self.dest / "main.js").read_text(), "old")
        self.assertEqual([p.name for p in self.plugins.iterdir()], [self.dest.name])

    def test_failed_enable_keeps_old_plugin(self):
        self.set("defaults-fails")
        link = self.plugins / "ras.iinaplugin.iinaplugin-dev"
        self.plugins.mkdir(parents=True)
        link.symlink_to(PLUGIN)
        self.run_setup("install", ok=False)
        self.assertEqual([p.name for p in self.plugins.iterdir()], [link.name])  # 새 것만 치우고 링크는 남긴다
        self.put(self.dest / "main.js", "old")
        self.run_setup("install", ok=False)
        self.assertEqual((self.dest / "main.js").read_text(), "old")

    def test_replaces_link_and_duplicates(self):
        source = self.put(self.home / "repo/ras.iinaplugin/main.js", "dev")
        self.plugins.mkdir(parents=True)
        link = self.plugins / "ras.iinaplugin.iinaplugin-dev"
        link.symlink_to(source.parent)
        self.put(self.plugins / "io.github.saibi.ras-2.iinaplugin/main.js")
        kept = [self.put(self.plugins / f"{n}/main.js") for n in ("io.github.saibi.ras-2x.iinaplugin", "io.iina.ytdl.iinaplugin")]
        self.run_setup("install")
        self.assertFalse(link.is_symlink())
        self.assertFalse((self.plugins / "io.github.saibi.ras-2.iinaplugin").exists())
        self.assertTrue(source.exists() and all(p.exists() for p in kept))

    def test_from_stdin(self):
        script = SETUP.read_text("utf-8")
        (self.home / "ras.iinaplugin").mkdir()  # 현재 폴더의 같은 이름은 쓰지 않는다
        self.assertIn("받지 못했습니다", self.run_setup("install", ok=False, stdin=script))
        for files, ok in (({"README.md"}, False), ({f"ras.iinaplugin/{n}" for n in ("Info.json", "main.js", "engine.py")}, True)):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w:gz") as tar:
                for name in files:
                    tar.add(ROOT / name, "my_vp-main/" + name)
            (self.fake / "tar").write_bytes(data.getvalue())
            self.run_setup("install", ok=ok, stdin=script)
            self.assertEqual(self.dest.exists(), ok)
            self.assertEqual(bool(self.calls("brew")), ok)
        self.assertEqual([p.name for p in self.fake.parent.iterdir() if p.name.startswith("tmp")], [])  # 임시 폴더를 치웠다


class Uninstall(Case):
    def setUp(self):
        super().setUp()
        for name in TABLE:
            self.model(name)
        source = self.put(self.home / "repo/ras.iinaplugin/main.js")
        lib = self.home / "Library"
        self.gone = [self.put(p) for p in (
            self.dest / "main.js", self.plugins / "io.github.saibi.ras-2.iinaplugin/main.js",
            self.plugins / ".data/io.github.saibi.ras/x", self.plugins / ".preferences/io.github.saibi.ras.plist",
            lib / "Caches/my_vp/ras/engine.lock", lib / "Logs/my_vp-ras.log", self.models / (BIG + ".my_vp.part"))]
        self.link = self.plugins / "ras.iinaplugin.iinaplugin-dev"
        self.link.symlink_to(source.parent)
        self.kept = [source, *(self.put(p) for p in (
            self.plugins / "io.iina.ytdl.iinaplugin/main.js", self.plugins / ".preferences/io.iina.opensub.plist",
            self.home / "Movies/a.ko.srt", self.models / "ggml-base.bin"))]

    def left_models(self):
        return {p.name for p in self.models.iterdir()} & set(TABLE)

    def answer(self, keys):
        """제어 터미널을 만들고 질문에 keys로 답한다"""
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(self.home)
            os.execve("/bin/bash", ["bash", str(SETUP), "uninstall"], self.env)
        output, sent, deadline = b"", False, time.monotonic() + 30
        while time.monotonic() < deadline:
            if not select.select([fd], [], [], 0.2)[0]:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            output += data
            if not sent and b"[y/N]" in output:
                os.write(fd, keys)
                sent = True
        else:
            os.kill(pid, signal.SIGKILL)
        os.close(fd)
        self.assertEqual(os.waitpid(pid, 0)[1], 0, output.decode("utf-8", "replace"))
        self.assertTrue(sent)

    def test_removes_only_ours(self):
        self.set("enabled")
        for _ in range(2):  # 두 번 실행해도 된다
            self.assertIn("남겨 두었습니다", self.run_setup("uninstall"))
            self.assertEqual([p for p in self.gone if p.exists()], [])
            self.assertFalse(self.dest.exists() or self.link.is_symlink() or (self.home / "Library/Caches/my_vp").exists())
            self.assertEqual([p for p in self.kept if not p.exists()], [])
            self.assertEqual(self.left_models(), set(TABLE))  # 터미널이 없으면 묻지 않고 남긴다
        self.assertEqual(self.calls("defaults delete"), [f"defaults delete com.colliderli.iina {ENABLED}"])
        self.assertEqual(self.calls("brew"), [])

    def test_reports_failed_setting(self):
        self.set("enabled")
        self.set("defaults-fails")
        self.assertIn("설정에서", self.run_setup("uninstall", ok=False))

    def test_answers(self):
        for keys, left in ((b"n\n", True), (b"\n", True), (b"\x04", True), (b"y\n", False)):
            with self.subTest(keys):
                self.answer(keys)
                self.assertEqual(self.left_models(), set(TABLE) if left else set())
        self.assertTrue((self.models / "ggml-base.bin").exists())
        self.model(SMALL)
        self.answer(b"Y\n")
        self.assertEqual(self.left_models(), set())

    def test_refuses_while_running(self):
        before = self.tree()
        for code in ("0", "3"):  # 실행 중, 확인 실패
            self.set("pgrep", code)
            self.assertIn("IINA를 종료", self.run_setup("uninstall", ok=False))
        self.set("pgrep", "1")
        self.stub("perl")
        self.assertIn("정리 중", self.run_setup("uninstall", ok=False))
        self.assertEqual(self.tree(), before)


if __name__ == "__main__":
    unittest.main()
