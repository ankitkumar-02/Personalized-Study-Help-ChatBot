from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import os
import socket
import threading
import time
import uuid
import urllib.parse
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from studyhelp.analysis import (
    QuizQuestion,
    answer_question,
    build_core_takeaways,
    build_review_plan,
    build_resource_recommendations,
    evaluate_answer,
    extract_topics,
    generate_quiz,
    summarize_text,
)
from studyhelp.content import ExtractedSource, load_source, load_uploaded_file


ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
SESSIONS: dict[str, "StudySession"] = {}
SESSIONS_LOCK = threading.Lock()


@dataclass
class StudySession:
    session_id: str
    source: ExtractedSource
    summary: str
    topics: list[dict[str, str]]
    takeaways: list[str]
    review_plan: list[str]
    resources: list[dict[str, str]]
    quiz: list[QuizQuestion]
    learning_goal: str = ""
    created_at: float = field(default_factory=time.time)
    chat_history: list[dict[str, str]] = field(default_factory=list)


def _json_response(handler: BaseHTTPRequestHandler, payload: dict[str, object], status: int = 200) -> None:
    raw = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, object]:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length).decode("utf-8") if length else "{}"
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError as error:
        raise ValueError("Request body must be valid JSON.") from error
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    return payload


def _session_to_payload(session: StudySession) -> dict[str, object]:
    return {
        "sessionId": session.session_id,
        "source": session.source.as_dict(),
        "summary": session.summary,
        "takeaways": session.takeaways,
        "reviewPlan": session.review_plan,
        "topics": session.topics,
        "recommendations": session.resources,
        "quiz": [question.as_dict() for question in session.quiz],
    }


def _extract_inline_file(body: dict[str, object]) -> tuple[str, str, bytes] | None:
    inline_file = body.get("inlineFile")
    if not isinstance(inline_file, dict):
        return None
    file_name = str(inline_file.get("name", "uploaded-file")).strip() or "uploaded-file"
    content_type = str(inline_file.get("contentType", "application/octet-stream")).strip()
    raw_data = str(inline_file.get("data", "")).strip()
    if not raw_data:
        raise ValueError("Uploaded file data was empty.")
    try:
        payload = base64.b64decode(raw_data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Uploaded file data could not be decoded.") from error
    return file_name, content_type, payload


def analyze_source(content_type: str, source_url: str, learning_goal: str, inline_file: tuple[str, str, bytes] | None = None) -> StudySession:
    if inline_file:
        file_name, file_content_type, raw_data = inline_file
        source = load_uploaded_file(content_type, file_name, file_content_type, raw_data)
    else:
        source = load_source(content_type, source_url)
    summary = summarize_text(source.text)
    topics = extract_topics(source.text)
    takeaways = build_core_takeaways(source.title, summary, topics, learning_goal)
    review_plan = build_review_plan(summary, topics, learning_goal)
    resources = build_resource_recommendations(topics, source.title, learning_goal)
    quiz = generate_quiz(summary, topics, source.text)
    session = StudySession(
        session_id=str(uuid.uuid4()),
        source=source,
        summary=summary,
        topics=topics,
        takeaways=takeaways,
        review_plan=review_plan,
        resources=resources,
        quiz=quiz,
        learning_goal=learning_goal.strip(),
    )
    with SESSIONS_LOCK:
        SESSIONS[session.session_id] = session
    return session


class StudyRequestHandler(BaseHTTPRequestHandler):
    server_version = "StudyHelp/1.0"

    def do_GET(self) -> None:
        request_path = urllib.parse.urlparse(self.path).path
        if request_path in {"/", "/index.html"}:
            self._serve_file(STATIC_DIR / "index.html")
            return
        if request_path == "/health":
            _json_response(self, {"status": "ok"})
            return
        if request_path.startswith("/static/"):
            target = (STATIC_DIR / request_path.removeprefix("/static/")).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._serve_file(target)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        try:
            if self.path == "/api/analyze":
                body = _read_json(self)
                inline_file = _extract_inline_file(body)
                session = analyze_source(
                    str(body.get("contentType", "auto")),
                    str(body.get("sourceUrl", "")),
                    str(body.get("learningGoal", "")),
                    inline_file,
                )
                _json_response(self, {"ok": True, **_session_to_payload(session)})
                return

            if self.path == "/api/quiz/answer":
                body = _read_json(self)
                session = self._require_session(str(body.get("sessionId", "")))
                question_id = str(body.get("questionId", "")).strip()
                answer = str(body.get("answer", "")).strip()
                question = next((item for item in session.quiz if item.question_id == question_id), None)
                if not question:
                    raise ValueError("Quiz question not found for this session.")
                result = evaluate_answer(question, answer)
                _json_response(self, {"ok": True, "result": result})
                return

            if self.path == "/api/chat":
                body = _read_json(self)
                session = self._require_session(str(body.get("sessionId", "")))
                question = str(body.get("question", "")).strip()
                if not question:
                    raise ValueError("Please enter a follow-up question.")
                reply = answer_question(question, session.source.text, session.summary, session.topics)
                session.chat_history.append({"role": "user", "content": question})
                session.chat_history.append({"role": "assistant", "content": str(reply["answer"])})
                _json_response(self, {"ok": True, **reply})
                return

            self.send_error(HTTPStatus.NOT_FOUND)
        except ValueError as error:
            _json_response(self, {"ok": False, "error": str(error)}, status=400)
        except Exception as error:  # pragma: no cover
            _json_response(self, {"ok": False, "error": f"Unexpected server error: {error}"}, status=500)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def _serve_file(self, file_path: Path) -> None:
        payload = file_path.read_bytes()
        mime, _ = mimetypes.guess_type(str(file_path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _require_session(self, session_id: str) -> StudySession:
        with SESSIONS_LOCK:
            session = SESSIONS.get(session_id)
        if not session:
            raise ValueError("Session expired or not found. Please analyze a source first.")
        return session


def _pick_port(host: str, preferred_port: int) -> int:
    for candidate in range(preferred_port, preferred_port + 10):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if sock.connect_ex((host, candidate)) != 0:
                return candidate
    raise OSError(f"No free port found from {preferred_port} to {preferred_port + 9}.")


def run(host: str | None = None, port: int | None = None) -> None:
    host = host or os.environ.get("STUDYHELP_HOST", "127.0.0.1")
    preferred_port = port or int(os.environ.get("STUDYHELP_PORT", "8001"))
    actual_port = _pick_port(host, preferred_port)
    httpd = ThreadingHTTPServer((host, actual_port), StudyRequestHandler)
    if actual_port != preferred_port:
        print(f"Port {preferred_port} was busy, so Study Help moved to http://{host}:{actual_port}")
    else:
        print(f"Study Help is running at http://{host}:{actual_port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    run()
