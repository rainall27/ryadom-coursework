import os
import secrets
from datetime import timedelta
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from .db import close_db


def create_app(config=None):
    root = Path(__file__).resolve().parent.parent
    instance = root / 'instance'
    instance.mkdir(exist_ok=True)
    key = os.environ.get('SECRET_KEY')
    if not key:
        key_file = instance / '.secret'
        if not key_file.exists():
            try:
                with key_file.open('x', encoding='utf-8') as file:
                    file.write(secrets.token_hex(32))
            except FileExistsError:
                pass
        key = key_file.read_text(encoding='utf-8').strip()
    app = Flask(__name__, template_folder=str(root/'frontend/templates'), static_folder=str(root/'frontend/static'))
    app.config.update(SECRET_KEY=key, DATABASE=str(instance/'ryadom.db'), UPLOAD_FOLDER=str(instance/'uploads'),
                      MAX_CONTENT_LENGTH=17*1024*1024, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE') == '1',
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    if config:
        app.config.update(config)
    Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)
    from .routes import bp
    app.register_blueprint(bp)

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = {400:'Проверьте данные запроса.',401:'Войдите в аккаунт.',403:'Недостаточно прав.',404:'Страница не найдена.',409:'Данные изменились. Обновите страницу.',413:'Слишком большой объём файлов.',429:'Слишком много попыток. Повторите позже.'}.get(error.code, error.description)
        if request.path.startswith('/api/'):
            return jsonify(error=message), error.code
        return render_template('error.html', message=message, code=error.code), error.code
    return app
