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

    return app
