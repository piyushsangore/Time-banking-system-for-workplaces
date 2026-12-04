import click
from flask import Flask, redirect, url_for
from pymongo.errors import PyMongoError

from config import Config
from database import credit_transactions
from routes.auth_routes import auth_bp
from routes.task_routes import task_bp
from security import csrf_token, protect_csrf


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')
    app.jinja_env.globals['csrf_token'] = csrf_token
    app.before_request(protect_csrf)

    @app.cli.command('init-credit-history')
    def init_credit_history():
        """Create the index used to page through each user's credit history."""
        try:
            credit_transactions.create_index(
                [('user_id', 1), ('created_at', -1), ('_id', -1)], name='user_credit_history',
            )
        except PyMongoError as error:
            raise click.ClickException(
                f'Could not initialize the credit history index ({type(error).__name__}).'
            ) from None

    @app.route('/')
    def home():
        return redirect(url_for('auth.login'))

    app.register_blueprint(auth_bp)
    app.register_blueprint(task_bp)

    return app


app = create_app()


if __name__ == '__main__':
    app.run(debug=app.debug)
