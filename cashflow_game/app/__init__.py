import os

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event as sa_event

from config import BASE_DIR, Config

db = SQLAlchemy()


def _init_sqlite(engine):
    if engine.dialect.name != 'sqlite':
        return

    @sa_event.listens_for(engine, 'connect')
    def set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA busy_timeout=30000')
        cursor.close()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    db.init_app(app)

    os.makedirs(os.path.join(BASE_DIR, 'instance'), exist_ok=True)

    if app.config['TRUST_PROXY']:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    with app.app_context():
        from . import models
        from .routes import init_routes
        init_routes(app)
        _init_sqlite(db.engine)
        db.create_all()

    asset_version = _asset_version(app.static_folder)

    @app.context_processor
    def inject_asset_version():
        return {'asset_version': asset_version}

    return app


def _asset_version(static_folder):
    """Short content hash of the static assets, so phones never keep stale CSS/JS."""
    import hashlib
    digest = hashlib.sha256()
    for name in ('style.css', 'game.js'):
        path = os.path.join(static_folder, name)
        if os.path.exists(path):
            with open(path, 'rb') as handle:
                digest.update(handle.read())
    return digest.hexdigest()[:10]
