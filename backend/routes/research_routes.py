from flask import Blueprint, request, jsonify, send_file, session
from backend.utils.config import Config
from backend.utils.logger import logger
from werkzeug.utils import secure_filename
import io
import os
import secrets
import tempfile
import threading

research_bp = Blueprint('research', __name__)
_lock = threading.Lock()
_job = {"owner": None, "running": False, "status": "Idle", "result": None, "agent": None}


def owner():
    if not session.get("research_owner"):
        session["research_owner"] = secrets.token_hex(24)
    return session["research_owner"]


def make_coordinator():
    from backend.agents.coordinator import CoordinatorAgent
    return CoordinatorAgent()


def current_status():
    key = owner()
    with _lock:
        if _job["owner"] != key:
            return {"status": "Idle", "progress": 0}
        if _job["running"] and _job["agent"] is not None:
            return _job["agent"].get_status()
        return {"status": _job["status"], "progress": 100 if _job["result"] is not None else 0}


def launch_research(topic):
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 500:
        return {"error": "Enter a topic of 1–500 characters."}, 400
    if not Config.HUGGINGFACE_TOKEN:
        return {"error": "Research provider is not configured."}, 503
    key = owner()
    topic = topic.strip()
    with _lock:
        if _job["running"]:
            return {"error": "A research job is already running. Try again shortly."}, 409
        _job.update(owner=key, running=True, result=None, agent=None, status="Starting…")
    max_results = session.get("max_results", Config.MAX_SEARCH_RESULTS)

    def worker():
        old_max = Config.MAX_SEARCH_RESULTS
        try:
            Config.MAX_SEARCH_RESULTS = max_results
            agent = make_coordinator()
            with _lock:
                _job["agent"] = agent
            result = agent.run_research_workflow(topic)
            with _lock:
                _job.update(result=result, status="Research complete")
        except Exception:
            logger.exception("Research job failed")
            with _lock:
                _job["status"] = "Error: research failed. Please try again."
        finally:
            Config.MAX_SEARCH_RESULTS = old_max
            with _lock:
                _job.update(running=False, agent=None)

    threading.Thread(target=worker, daemon=True).start()
    session["topic"] = topic
    return {"message": "Research started", "topic": topic}, 202


@research_bp.route('/research', methods=['POST'])
def start_research():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="JSON object required"), 400
    result, status = launch_research(data.get("topic"))
    return jsonify(result), status


@research_bp.route('/status')
def get_status():
    return jsonify(current_status())


def own_result():
    key = owner()
    with _lock:
        return _job["result"] if _job["owner"] == key and not _job["running"] else None


@research_bp.route('/result')
def get_result():
    result = own_result()
    if result is None:
        return jsonify(error="No research result available yet."), 404
    return jsonify(result)


@research_bp.route('/settings', methods=['POST'])
def update_settings():
    data = request.get_json(silent=True)
    try:
        value = int(data.get("maxResults")) if isinstance(data, dict) else 0
        if not 1 <= value <= 10:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(error="maxResults must be between 1 and 10."), 400
    session["max_results"] = value
    return jsonify(message="Settings updated successfully")


@research_bp.route('/upload-pdf', methods=['POST'])
def upload_pdf():
    # Uploads were never connected to the research pipeline. Do not retain private documents.
    return jsonify(error="PDF ingestion is not currently supported."), 501


@research_bp.route('/report')
def get_report():
    fmt = request.args.get("format", "pdf").lower()
    if fmt not in ("pdf", "docx"):
        return jsonify(error="Unsupported report format"), 400
    result = own_result()
    if result is None:
        return jsonify(error="No research data available. Run research first."), 404
    from backend.services.report_service import ReportService
    name = secure_filename(result.get("topic", "report"))[:100] or "report"
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, f"{name}_report.{fmt}")
        generate = ReportService.generate_pdf if fmt == "pdf" else ReportService.generate_docx
        if not generate(result.get("report", {}), path) or not os.path.isfile(path):
            return jsonify(error="Failed to generate report."), 500
        with open(path, "rb") as file:
            buffer = io.BytesIO(file.read())
    return send_file(buffer, as_attachment=True, download_name=f"{name}_report.{fmt}")


def reset_owned_result():
    key = owner()
    with _lock:
        if _job["owner"] == key and not _job["running"]:
            _job.update(owner=None, result=None, status="Idle")
    session.pop("topic", None)
