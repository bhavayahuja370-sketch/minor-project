"""Code Field: compile and run Java and C on THIS computer.

Python, JavaScript, HTML and SQL run in the browser (static/js/code.js). Java and C
can't, so they run here, with hard limits, and ONLY for a browser on this same
computer:
  * the request must come from 127.0.0.1 / ::1, to a localhost Host header
    (blocks other devices on the network and DNS-rebinding tricks), and
  * carry the X-Nova-Runner header (a web page on another site can't send it
    without a CORS preflight, which this server never approves).
Set NOVA_LOCAL_RUNNER=0 in .env to switch it off completely.

A run is interactive: the browser starts it, polls for output, and sends lines
to the program's stdin while it runs (scanf / Scanner work like a terminal).
Limits: compile 30 s, CPU time per program (content.CODE_FIELD language
"seconds"), 5 minutes wall clock, 200 KB of output, 3 runs at a time.
"""
import codecs
import glob
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

from flask import Blueprint, jsonify, request

import content

bp = Blueprint("runner", __name__, url_prefix="/api/code")

SERVER_LANGS = ("java", "c")
COMPILE_LIMIT = 30          # seconds
WALL_LIMIT = 300            # seconds, even if the program is just waiting for input
OUTPUT_LIMIT = 200_000      # characters
MAX_RUNS = 3
FORGET_AFTER = 120          # seconds after a run ends (or the page stops polling)

# Where winget / installers put the tools, so a fresh install works without
# restarting Nova (the running server still has the old PATH).
TOOL_GLOBS = {
    "javac": [r"C:\Program Files\Eclipse Adoptium\jdk-*\bin\javac.exe", r"C:\Program Files\Java\jdk*\bin\javac.exe",
              r"C:\Program Files\Microsoft\jdk-*\bin\javac.exe"],
    "gcc": [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\BrechtSanders.WinLibs*\mingw64\bin\gcc.exe"),
            r"C:\msys64\ucrt64\bin\gcc.exe", r"C:\msys64\mingw64\bin\gcc.exe", r"C:\MinGW\bin\gcc.exe"],
}

C_PRELUDE = (
    "#include <stdio.h>\n"
    "/* Nova: unbuffered output, so printf prompts show before scanf waits. */\n"
    "__attribute__((constructor)) static void nova_unbuffered(void) {\n"
    "    setvbuf(stdout, NULL, _IONBF, 0);\n"
    "    setvbuf(stderr, NULL, _IONBF, 0);\n"
    "}\n"
)


def enabled():
    return os.getenv("NOVA_LOCAL_RUNNER", "1").strip() != "0"


def find_tool(name):
    found = shutil.which(name)
    if found:
        return found
    for pattern in TOOL_GLOBS.get(name, []):
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[-1]           # newest version
    return None


def availability():
    """Which server languages can run here: {'java': bool, 'c': bool}."""
    javac = find_tool("javac")
    java_ok = bool(javac and os.path.exists(os.path.join(os.path.dirname(javac), "java" + (".exe" if os.name == "nt" else ""))))
    return {"java": java_ok, "c": bool(find_tool("gcc"))}


def is_local():
    host = (request.host or "").rsplit(":", 1)[0].strip("[]").lower()
    return request.remote_addr in ("127.0.0.1", "::1") and host in ("localhost", "127.0.0.1", "::1")


def _refuse():
    """None if this request may run code, else an error response."""
    if not enabled() or not is_local():
        return jsonify({"error": content.CODE_FIELD["not_local"]}), 403
    if request.headers.get("X-Nova-Runner") != "1":
        return jsonify({"error": "Missing runner header."}), 403
    return None


# ---------------------------------------------------------------------------
# Building the commands (tests replace this to avoid needing real compilers)
# ---------------------------------------------------------------------------
def java_class(code):
    """The class to run: the public class, else the first class with main()."""
    public = re.search(r"\bpublic\s+(?:final\s+|abstract\s+)*class\s+([A-Za-z_]\w*)", code)
    if public:
        return public.group(1)
    for match in re.finditer(r"\bclass\s+([A-Za-z_]\w*)", code):
        rest = code[match.end():]
        if re.search(r"\bstatic\s+void\s+main\s*\(", rest.split("class ", 1)[0]):
            return match.group(1)
    return "Main"


def build_commands(language, folder, code):
    """Write the source file; return (compile_cmd or None, run_cmd, tool_dir)."""
    if language == "java":
        javac = find_tool("javac")
        bin_dir = os.path.dirname(javac)
        name = java_class(code)
        source = os.path.join(folder, name + ".java")
        with open(source, "w", encoding="utf-8") as f:
            f.write(code)
        java = os.path.join(bin_dir, "java")
        return ([javac, "-encoding", "UTF-8", "-d", folder, source],
                [java, "-Xmx256m", "-Xss16m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1",
                 "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", folder, name], bin_dir)
    gcc = find_tool("gcc")
    source = os.path.join(folder, "main.c")
    prelude = os.path.join(folder, "nova_prelude.h")
    exe = os.path.join(folder, "main.exe" if os.name == "nt" else "main")
    with open(source, "w", encoding="utf-8") as f:
        f.write(code)
    with open(prelude, "w", encoding="utf-8") as f:
        f.write(C_PRELUDE)
    return ([gcc, "-std=c11", "-O0", "-Wall", "-include", prelude, source, "-o", exe, "-lm"], [exe], os.path.dirname(gcc))


# ---------------------------------------------------------------------------
# CPU time of a running program (waiting for input uses none)
# ---------------------------------------------------------------------------
def cpu_seconds(proc):
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            times = [wintypes.FILETIME() for _ in range(4)]
            ok = ctypes.windll.kernel32.GetProcessTimes(wintypes.HANDLE(int(proc._handle)), *map(ctypes.byref, times))
            if not ok:
                return None
            secs = lambda ft: ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7   # noqa: E731
            return secs(times[2]) + secs(times[3])
        with open(f"/proc/{proc.pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------
class Run:
    def __init__(self, language, code):
        self.id = secrets.token_urlsafe(12)
        self.language = language
        self.code = code
        self.seconds = next(lang["seconds"] for lang in content.CODE_FIELD["languages"] if lang["id"] == language)
        self.folder = tempfile.mkdtemp(prefix="nova-run-")
        self.chunks = []              # [(kind, text)]  kind: "" | "err" | "info"
        self.size = 0
        self.state = "compiling"      # compiling → running → done
        self.exit_code = None
        self.ended = None             # why it stopped early: "timeout" | "limit" | "stopped" | "compile"
        self.proc = None
        self.lock = threading.Lock()
        self.last_seen = time.time()
        self.finished_at = None
        self.started_at = None
        self.cpu = 0.0

    # output ---------------------------------------------------------------
    def add(self, kind, text):
        text = text.replace("\r", "").replace(self.folder + os.sep, "").replace(self.folder, "")
        if not text:
            return
        with self.lock:
            if self.size >= OUTPUT_LIMIT:
                return
            room = OUTPUT_LIMIT - self.size
            self.chunks.append((kind, text[:room]))
            self.size += min(len(text), room)
            if self.size >= OUTPUT_LIMIT and self.ended is None:
                self.ended = "limit"
        if self.ended == "limit":
            self.kill()

    def _pump(self, stream, kind):
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        fd = stream.fileno()
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            self.add(kind, decoder.decode(data))
        self.add(kind, decoder.decode(b"", final=True))

    # lifecycle ------------------------------------------------------------
    def start(self):
        threading.Thread(target=self._main, daemon=True).start()

    def _env(self, tool_dir):
        env = dict(os.environ)
        env["PATH"] = tool_dir + os.pathsep + env.get("PATH", "")   # MinGW runtime DLLs, java next to javac
        for secret in [k for k in env if k.endswith("_API_KEY") or k in ("FLASK_SECRET_KEY",)]:
            env.pop(secret)                                          # programs never see Nova's keys
        return env

    def _main(self):
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            compile_cmd, run_cmd, tool_dir = build_commands(self.language, self.folder, self.code)
            env = self._env(tool_dir)
            if compile_cmd:
                try:
                    result = subprocess.run(compile_cmd, cwd=self.folder, env=env, capture_output=True,
                                            timeout=COMPILE_LIMIT, creationflags=flags)
                except subprocess.TimeoutExpired:
                    self.add("err", "Compiling took too long.\n")
                    self.ended = "compile"
                    return
                errors = (result.stdout + result.stderr).decode("utf-8", "replace")
                if result.returncode != 0:
                    self.add("err", errors)
                    self.ended = "compile"
                    return
                if errors.strip():
                    self.add("info", errors)      # warnings: shown, but the program still runs
            if self.ended == "stopped":
                return
            self.proc = subprocess.Popen(run_cmd, cwd=self.folder, env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
            self.state = "running"
            self.started_at = time.time()
            pumps = [threading.Thread(target=self._pump, args=(self.proc.stdout, ""), daemon=True),
                     threading.Thread(target=self._pump, args=(self.proc.stderr, "err"), daemon=True)]
            for p in pumps:
                p.start()
            while self.proc.poll() is None:
                time.sleep(0.1)
                used = cpu_seconds(self.proc)
                if used is not None:
                    self.cpu = used
                too_long = (used is not None and used > self.seconds) or time.time() - self.started_at > WALL_LIMIT
                if too_long and self.ended is None:
                    self.ended = "timeout"
                    self.kill()
            for p in pumps:
                p.join(timeout=2)
            self.exit_code = self.proc.returncode
        except Exception as error:      # never leave a run hanging
            self.add("err", f"Could not run the program: {type(error).__name__}: {error}\n")
            self.ended = self.ended or "compile"
        finally:
            if self.proc:
                for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
                    try:
                        pipe.close()
                    except OSError:
                        pass
            self.state = "done"
            self.finished_at = time.time()
            shutil.rmtree(self.folder, ignore_errors=True)

    def send(self, text):
        if self.state != "running" or not self.proc or self.proc.poll() is not None:
            return False
        try:
            self.proc.stdin.write((text + "\n").encode("utf-8"))
            self.proc.stdin.flush()
            return True
        except OSError:
            return False

    def kill(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass

    def stop(self):
        if self.ended is None:
            self.ended = "stopped"
        self.kill()

    def view(self, since):
        with self.lock:
            chunks = self.chunks[since:]
            total = len(self.chunks)
        took = (self.finished_at or time.time()) - self.started_at if self.started_at else 0
        return {"chunks": chunks, "next": total, "state": self.state, "exit_code": self.exit_code,
                "ended": self.ended, "seconds": round(took, 2), "cpu": round(self.cpu, 2)}


RUNS = {}
RUNS_LOCK = threading.Lock()


def _tidy():
    now = time.time()
    with RUNS_LOCK:
        for run_id, run in list(RUNS.items()):
            gone = now - run.last_seen > 30                       # the page closed or moved on
            old = run.finished_at and now - run.finished_at > FORGET_AFTER
            if gone or old:
                run.stop()
                if run.state == "done" or gone:
                    RUNS.pop(run_id, None)


def _get(run_id):
    run = RUNS.get(run_id)
    if run:
        run.last_seen = time.time()
    return run


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@bp.post("/start")
def start():
    refused = _refuse()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    language, code = data.get("language"), data.get("code")
    if language not in SERVER_LANGS or not isinstance(code, str) or not code.strip():
        return jsonify({"error": "Choose Java or C and write some code."}), 400
    if len(code) > 100_000:
        return jsonify({"error": "That program is too long."}), 400
    if not availability()[language]:
        return jsonify({"error": content.CODE_FIELD["not_installed"][language], "missing": True}), 409
    _tidy()
    with RUNS_LOCK:
        if sum(r.state != "done" for r in RUNS.values()) >= MAX_RUNS:
            return jsonify({"error": "Too many programs are running. Stop one and try again."}), 429
        run = Run(language, code)
        RUNS[run.id] = run
    run.start()
    return jsonify({"id": run.id})


@bp.get("/poll/<run_id>")
def poll(run_id):
    refused = _refuse()
    if refused:
        return refused
    run = _get(run_id)
    if not run:
        return jsonify({"error": "This run has ended."}), 404
    try:
        since = max(0, int(request.args.get("since", 0)))
    except ValueError:
        since = 0
    return jsonify(run.view(since))


@bp.post("/input/<run_id>")
def send_input(run_id):
    refused = _refuse()
    if refused:
        return refused
    run = _get(run_id)
    text = str((request.get_json(silent=True) or {}).get("text", ""))[:10_000]
    if not run or not run.send(text):
        return jsonify({"error": "The program isn't waiting for input any more."}), 409
    return jsonify({"ok": True})


@bp.post("/stop/<run_id>")
def stop(run_id):
    refused = _refuse()
    if refused:
        return refused
    run = _get(run_id)
    if run:
        run.stop()
    return jsonify({"ok": True})
