import os


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _as_bool(value):
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


DEFAULT_DEV_SECRET = 'dev-secret-change-me'


def production_secret_problem(secret):
    """Return a reason why `secret` is unsafe for production, or None."""
    secret = (secret or '').strip()
    if not secret:
        return 'SECRET_KEY no está definida'
    if secret in {DEFAULT_DEV_SECRET, 'cambiar-esta-clave-en-produccion', 'pon-aqui-una-clave-aleatoria'}:
        return 'SECRET_KEY usa un valor de ejemplo'
    if len(secret) < 32:
        return 'SECRET_KEY debe tener al menos 32 caracteres'
    return None


class Config:
    SECRET_KEY = (os.environ.get('SECRET_KEY') or '').strip() or DEFAULT_DEV_SECRET

    DATABASE_URL = os.environ.get('DATABASE_URL') or 'sqlite:///' + os.path.join(BASE_DIR, 'instance', 'cashflow.db').replace('\\', '/')
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'connect_args': {'timeout': 30}}

    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get('SESSION_COOKIE_SECURE', 'false'))

    SEND_FILE_MAX_AGE_DEFAULT = 3600

    TRUST_PROXY = _as_bool(os.environ.get('TRUST_PROXY', 'true'))