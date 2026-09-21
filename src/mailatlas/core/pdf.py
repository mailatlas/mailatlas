from __future__ import annotations

import os
import signal
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .html_security import sanitize_html_document


_BROWSER_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
]

_PDF_RENDER_TIMEOUT_SECONDS = 45.0
_PDF_CAPTURE_TIMEOUT_MS = 5000


class _DenyProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _deny(self) -> None:
        self.send_response(403)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def do_CONNECT(self) -> None:
        self._deny()

    def do_DELETE(self) -> None:
        self._deny()

    def do_GET(self) -> None:
        self._deny()

    def do_HEAD(self) -> None:
        self._deny()

    def do_OPTIONS(self) -> None:
        self._deny()

    def do_PATCH(self) -> None:
        self._deny()

    def do_POST(self) -> None:
        self._deny()

    def do_PUT(self) -> None:
        self._deny()

    def log_message(self, format: str, *args: object) -> None:
        return


class _LoopbackDenyProxy(ThreadingHTTPServer):
    daemon_threads = True


@contextmanager
def _deny_network_proxy() -> Iterator[int]:
    server = _LoopbackDenyProxy(("127.0.0.1", 0), _DenyProxyHandler)
    thread = threading.Thread(
        target=server.serve_forever,
        name="mailatlas-pdf-deny-proxy",
        daemon=True,
    )
    thread.start()
    try:
        yield int(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _resolve_browser(browser_value: str) -> Path | None:
    candidate = Path(browser_value).expanduser()
    if candidate.exists():
        return candidate.resolve()

    resolved = shutil.which(browser_value)
    if resolved:
        return Path(resolved).resolve()
    return None


def find_pdf_browser() -> Path:
    configured = os.getenv("MAILATLAS_PDF_BROWSER")
    if configured:
        resolved = _resolve_browser(configured)
        if resolved:
            return resolved
        raise RuntimeError(
            "MAILATLAS_PDF_BROWSER is set, but the configured browser executable was not found: "
            f"{configured}"
        )

    for candidate in _BROWSER_CANDIDATES:
        resolved = _resolve_browser(candidate)
        if resolved:
            return resolved

    raise RuntimeError(
        "No Chrome/Chromium executable was found for PDF export. Install Chrome or Chromium, "
        "or set MAILATLAS_PDF_BROWSER to a browser executable."
    )


def _renderer_error_detail(stdout: str, stderr: str) -> str:
    detail = (stderr or stdout).strip()
    if not detail:
        return ""
    return f" Renderer output: {detail[-2000:]}"


def _is_complete_pdf(path: Path) -> bool:
    try:
        if path.stat().st_size < 8:
            return False
        with path.open("rb") as handle:
            if not handle.read(5).startswith(b"%PDF-"):
                return False
            handle.seek(max(0, path.stat().st_size - 1024))
            return b"%%EOF" in handle.read()
    except OSError:
        return False


def _stop_browser_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


def _run_pdf_browser(
    command: list[str],
    staged_output: Path,
    stdout_path: Path,
    stderr_path: Path,
) -> tuple[int, str, str]:
    popen_kwargs: dict[str, object] = {}
    if os.name == "posix":
        popen_kwargs["start_new_session"] = True
    elif hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    started = time.monotonic()
    stable_since: float | None = None
    last_size = -1
    with stdout_path.open("w", encoding="utf-8") as renderer_stdout:
        with stderr_path.open("w", encoding="utf-8") as renderer_stderr:
            process = subprocess.Popen(
                command,
                stdout=renderer_stdout,
                stderr=renderer_stderr,
                text=True,
                **popen_kwargs,
            )
            try:
                while True:
                    now = time.monotonic()
                    returncode = process.poll()
                    if returncode is not None:
                        break
                    if _is_complete_pdf(staged_output):
                        size = staged_output.stat().st_size
                        if size != last_size:
                            last_size = size
                            stable_since = now
                        elif stable_since is not None and now - stable_since >= 0.1:
                            _stop_browser_process(process)
                            returncode = 0
                            break
                    if now - started >= _PDF_RENDER_TIMEOUT_SECONDS:
                        raise subprocess.TimeoutExpired(command, _PDF_RENDER_TIMEOUT_SECONDS)
                    time.sleep(0.05)
            finally:
                _stop_browser_process(process)

    return (
        returncode,
        stdout_path.read_text(encoding="utf-8"),
        stderr_path.read_text(encoding="utf-8"),
    )


def render_pdf_from_html(
    html_path: str | Path,
    pdf_path: str | Path,
    *,
    allowed_assets: Mapping[Path, str] | None = None,
    fallback_text: str | None = None,
) -> Path:
    source = Path(html_path).expanduser().resolve()
    destination = Path(pdf_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    browser = find_pdf_browser()
    source_content = source.read_text(encoding="utf-8")

    output_fd, output_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".pdf",
        dir=destination.parent,
    )
    os.close(output_fd)
    staged_output = Path(output_name)
    staged_output.unlink()

    try:
        with tempfile.TemporaryDirectory(prefix="mailatlas-pdf-") as stage_name:
            stage = Path(stage_name)
            staged_html = stage / "document.html"
            staged_html.write_text(
                sanitize_html_document(
                    source_content,
                    source_path=source,
                    allowed_assets=allowed_assets,
                    fallback_text=fallback_text,
                ),
                encoding="utf-8",
            )
            with _deny_network_proxy() as proxy_port:
                command = [
                    browser.as_posix(),
                    "--headless",
                    "--disable-gpu",
                    "--disable-background-networking",
                    "--disable-background-mode",
                    "--disable-breakpad",
                    "--disable-component-update",
                    "--disable-default-apps",
                    "--disable-extensions",
                    "--disable-features=OptimizationHints,Translate,MediaRouter",
                    "--disable-javascript",
                    "--disable-sync",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                    "--metrics-recording-only",
                    "--no-first-run",
                    "--proxy-bypass-list=<-loopback>",
                    f"--proxy-server=http://127.0.0.1:{proxy_port}",
                    f"--timeout={_PDF_CAPTURE_TIMEOUT_MS}",
                    f"--print-to-pdf={staged_output.as_posix()}",
                    "--print-to-pdf-no-header",
                    staged_html.as_uri(),
                ]
                renderer_stdout_path = stage / "renderer.stdout"
                renderer_stderr_path = stage / "renderer.stderr"
                try:
                    returncode, renderer_stdout, renderer_stderr = _run_pdf_browser(
                        command,
                        staged_output,
                        renderer_stdout_path,
                        renderer_stderr_path,
                    )
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError(
                        f"PDF export timed out using {browser.name} after {_PDF_RENDER_TIMEOUT_SECONDS:.0f}s."
                    ) from exc

            if returncode != 0:
                raise RuntimeError(
                    f"PDF export failed using {browser.name} with exit code {returncode}."
                    f"{_renderer_error_detail(renderer_stdout, renderer_stderr)}"
                )
            if not staged_output.exists() or staged_output.stat().st_size <= 0:
                raise RuntimeError(
                    f"PDF export failed using {browser.name}."
                    f"{_renderer_error_detail(renderer_stdout, renderer_stderr)}"
                )
            if not _is_complete_pdf(staged_output):
                raise RuntimeError(f"PDF export failed using {browser.name}: renderer output was not a complete PDF.")

            staged_output.replace(destination)
            return destination
    finally:
        if staged_output.exists():
            staged_output.unlink()
