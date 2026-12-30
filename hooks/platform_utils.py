"""Native file locks and process boundaries shared by the installer and hooks."""

from contextlib import contextmanager
import os
import shlex
import sys


WINDOWS = os.name == "nt"


@contextmanager
def exclusive(file):
    if WINDOWS:
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def configure_stdio():
    if WINDOWS:
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")


def hook_command(package, mode):
    flags = ["-I", "-B"]
    tail = ["--compat"] if mode == "compat" else []
    if not WINDOWS:
        return shlex.join([sys.executable, *flags, str(package), *tail])

    # The native Windows hook runner wraps commandWindows in cmd /C "...".
    # Do not expand environment variables embedded in absolute paths.
    def quoted(value):
        if any(c in value for c in '"%!\r\n'):
            raise ValueError("Windows 安装路径含不支持的命令字符，请改用普通目录")
        return '"' + value + '"'

    return " ".join(
        [quoted(sys.executable), *flags, "-X", "utf8", quoted(str(package)), *tail]
    )


def probe_command(command):
    if WINDOWS:
        # Pass the raw command line like Codex, without CRT re-quoting the /C payload.
        shell = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
        return f'"{shell}" /d /s /c "{command}"'
    return shlex.split(command)
