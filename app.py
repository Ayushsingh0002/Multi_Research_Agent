from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from backend.routes.research_routes import research_bp, current_status, launch_research, reset_owned_result
from backend.utils.config import Config
from backend.utils.logger import logger
import os

def create_app():
    app = Flask(__name__)
    app.secret_key = Config.SECRET_KEY
    app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
    
    # Load configuration
    app.config.from_object(Config)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("PUBLIC_DEMO") == "1")
    
    # Register Backend Blueprints
    app.register_blueprint(research_bp, url_prefix='/api')
    
    # --- Frontend Routes ---
    
    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/dashboard')
    def dashboard():
        """
        Merged Dashboard Route.
        Uses the CoordinatorAgent's real-time status if available.
        """
        def get_timeline_step(progress):
            if progress >= 100: return 4
            if progress >= 90: return 3
            if progress >= 60: return 2
            if progress >= 30: return 1
            if progress >= 10: return 0
            return -1

        # Get real-time status from the backend coordinator
        status_data = current_status()
        is_researching = status_data["progress"] > 0 and status_data["progress"] < 100
        topic = session.get('topic', '')
        
        # Determine current step based on coordinator progress
        current_step = {
            "progress": status_data["progress"],
            "status": status_data["status"],
            "timeline": get_timeline_step(status_data["progress"])
        }
        
        # Define agents and their statuses based on current progress
        agents = [
            {"name": "Coordinator Agent", "status": "Active" if is_researching else "Idle", "task": status_data["status"] if is_researching else "Waiting..."},
            {"name": "Research Agent", "status": "Working" if 10 <= status_data['progress'] < 30 else ("Complete" if status_data['progress'] >= 30 else "Idle"), "task": "Searching sources" if 10 <= status_data['progress'] < 30 else "Pending..."},
            {"name": "Summarizer Agent", "status": "Working" if 60 <= status_data['progress'] < 80 else ("Complete" if status_data['progress'] >= 80 else "Idle"), "task": "Synthesizing" if 60 <= status_data['progress'] < 80 else "Pending..."},
            {"name": "Verification Agent", "status": "Working" if 80 <= status_data['progress'] < 95 else ("Complete" if status_data['progress'] >= 95 else "Idle"), "task": "Validating data" if 80 <= status_data['progress'] < 95 else "Pending..."},
            {"name": "Report Generator Agent", "status": "Working" if 95 <= status_data['progress'] < 100 else ("Complete" if status_data['progress'] == 100 else "Idle"), "task": "Finalizing PDF" if 95 <= status_data['progress'] < 100 else "Pending..."}
        ]

        # Auto-refresh if research is in progress
        refresh = is_researching

        return render_template('dashboard.html', 
                               agents=agents, 
                               is_researching=is_researching, 
                               current_step=current_step,
                               topic=topic,
                               refresh=refresh)

    @app.route('/start_research', methods=['POST'])
    def start_research():
        result, status = launch_research(request.form.get("topic"))
        if status != 202:
            return jsonify(result), status
        return redirect(url_for('dashboard'))

    @app.route('/reset_research', methods=['POST'])
    def reset_research():
        reset_owned_result()
        return redirect(url_for('dashboard'))

    @app.before_request
    def block_cross_site():
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site") == "cross-site":
            return jsonify(error="Cross-site request blocked"), 403

    @app.after_request
    def privacy_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    # Health check for the merged app
    @app.route('/health')
    def health():
        return jsonify({"status": "healthy", "mode": "merged"}), 200

    return app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Merged Multi Research Agent App on port {port}")
    app.run(host=os.getenv("HOST","127.0.0.1"), port=port, debug=False)
