import os

from app import create_app
from config import production_secret_problem

# gunicorn entrypoint: refuse to boot production with a guessable session key.
problem = production_secret_problem(os.environ.get('SECRET_KEY'))
if problem:
    raise RuntimeError(f'Configuración insegura: {problem}. Define SECRET_KEY (python -c "import secrets; print(secrets.token_hex(32))").')

app = create_app()
