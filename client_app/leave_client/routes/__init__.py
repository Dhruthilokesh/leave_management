from .ajax import bp as ajax_bp
from .pages import bp as pages_bp


def register_blueprints(app):
    app.register_blueprint(pages_bp)
    app.register_blueprint(ajax_bp)
