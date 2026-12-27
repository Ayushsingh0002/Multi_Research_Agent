from flask import Blueprint, request, jsonify, send_file
from backend.agents.coordinator import CoordinatorAgent
from backend.services.pdf_service import PDFService
from backend.services.report_service import ReportService
from backend.services.cache_service import CacheService
from backend.utils.logger import logger
from backend.utils.config import Config
import os
import threading

research_bp = Blueprint('research', __name__)
coordinator = CoordinatorAgent()
cache_service = CacheService()

# In-memory store for the latest completed research result
latest_research = {}


# ─── Start Research ───────────────────────────────────────────────────────────
@research_bp.route('/research', methods=['POST'])
def start_research():
    data = request.get_json(silent=True) or {}
    topic = data.get('topic', '') if isinstance(data, dict) else ''
    if not isinstance(topic, str) or len(topic) > 500:
        return jsonify({'error': 'Invalid topic'}), 400
    topic = topic.strip()
    use_cache = data.get('use_cache', True)

    if not topic:
        return jsonify({"error": "Topic is required"}), 400

    # Return cached result immediately if available
    if use_cache:
        cached = cache_service.get_cached_research(topic)
        if cached:
            latest_research['data'] = cached
            logger.info(f"Cache hit for topic: {topic}")
            return jsonify({"message": "Research retrieved from cache", "data": cached}), 200

    # Reset coordinator state for a fresh run
    coordinator.status = "Starting…"
    coordinator.progress = 0

    def background_research(t):
        try:
            result = coordinator.run_research_workflow(t)
            latest_research['data'] = result
            cache_service.cache_research(t, result)
        except Exception as e:
            logger.error(f"Background research failed: {e}")
            coordinator.status = f"Error: {e}"
            coordinator.progress = 0

    thread = threading.Thread(target=background_research, args=(topic,), daemon=True)
    thread.start()

    return jsonify({"message": "Research started", "topic": topic}), 202


# ─── Status Polling ───────────────────────────────────────────────────────────
@research_bp.route('/status', methods=['GET'])
def get_status():
    return jsonify(coordinator.get_status()), 200


# ─── Latest Result ────────────────────────────────────────────────────────────
@research_bp.route('/result', methods=['GET'])
def get_result():
    if 'data' not in latest_research:
        return jsonify({"error": "No research result available yet."}), 404

    result = latest_research['data']

    # Sources come directly from coordinator output (real titles + URLs)
    sources = result.get("sources", [])

    # Fallback: parse from citations if sources list missing
    if not sources:
        refs = result.get("report", {}).get("references", [])
        for r in (refs if isinstance(refs, list) else []):
            if isinstance(r, str):
                sources.append({"title": r, "url": "#"})
            elif isinstance(r, dict):
                sources.append(r)

    return jsonify({
        "topic":      result.get("topic", ""),
        "report":     result.get("report", {}),
        "confidence": result.get("confidence", 0),
        "sources":    sources,
    }), 200


# ─── Settings ─────────────────────────────────────────────────────────────────
@research_bp.route('/settings', methods=['POST'])
def update_settings():
    """
    Applies runtime settings from the frontend.
    Currently supports: maxResults (applied to Config at runtime).
    Model selection is handled by the fallback chain in LLMLoader.
    """
    data = request.get_json(silent=True) or {}
    max_results = data.get('maxResults')
    if max_results:
        try:
            Config.MAX_SEARCH_RESULTS = int(max_results)
            logger.info(f"Settings updated: MAX_SEARCH_RESULTS={Config.MAX_SEARCH_RESULTS}")
        except (ValueError, TypeError):
            return jsonify({"error": "Invalid maxResults value"}), 400

    return jsonify({"message": "Settings updated successfully"}), 200


# ─── Upload PDF ───────────────────────────────────────────────────────────────
@research_bp.route('/upload-pdf', methods=['POST'])
def upload_pdf():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if not file.filename:
        return jsonify({"error": "No selected file"}), 400
    try:
        file_path = PDFService.save_uploaded_file(file)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'message': 'File uploaded successfully', 'filename': os.path.basename(file_path)}), 200


# ─── Download Report ──────────────────────────────────────────────────────────
@research_bp.route('/report', methods=['GET'])
def get_report():
    format_type = request.args.get('format', 'pdf').lower()

    if 'data' not in latest_research:
        return jsonify({"error": "No research data available. Run research first."}), 404

    report_data = latest_research['data'].get('report', {})
    from werkzeug.utils import secure_filename
    topic = secure_filename(latest_research['data'].get('topic', 'report')) or 'report'
    if format_type not in ('pdf', 'docx'):
        return jsonify({'error': 'Unsupported report format'}), 400

    if format_type == 'pdf':
        output_path = os.path.join(Config.MEMORY_DIR, f"{topic}_report.pdf")
        result = ReportService.generate_pdf(report_data, output_path)
    else:
        output_path = os.path.join(Config.MEMORY_DIR, f"{topic}_report.docx")
        result = ReportService.generate_docx(report_data, output_path)

    if not result or not os.path.exists(output_path):
        return jsonify({"error": "Failed to generate report file."}), 500

    return send_file(
        output_path,
        as_attachment=True,
        download_name=os.path.basename(output_path)
    )
