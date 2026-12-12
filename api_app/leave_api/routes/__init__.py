from .auth import bp as auth_bp
from .employees import bp as employees_bp
from .health import bp as health_bp
from .leaves import bp as leaves_bp


def register_blueprints(app):
    for bp in (health_bp, auth_bp, leaves_bp, employees_bp):
        app.register_blueprint(bp)
