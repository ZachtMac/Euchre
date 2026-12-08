from flask import Flask

def create_app():
    app = Flask(__name__)

    # Import routes AFTER app exists
    from .routes import register_routes
    register_routes(app)

    from server.routes_admin import admin_bp
    app.register_blueprint(admin_bp)

    return app
