from flask import Blueprint, jsonify

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')

@ai_bp.route('/status')
def status():
    return jsonify({"status": "AI module is currently a work in progress (Dataset collection phase)"})