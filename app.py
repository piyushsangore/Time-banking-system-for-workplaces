import logging
from secrets import token_hex
from time import perf_counter

import click
from flask import Flask, g, redirect, render_template, request, session, url_for
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

from config import Config
from database import auth_sessions, credit_transactions, db, tasks_collection
from models.task_discovery import initialize_discovery
from routes.auth_routes import auth_bp
from routes.task_routes import task_bp
from security import SESSION_LIFETIME, csrf_token, current_account, protect_csrf


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if app.config['TIMEBANK_TIMING']:
        app.logger.setLevel(logging.INFO)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=SESSION_LIFETIME, SESSION_REFRESH_EACH_REQUEST=False,
    )
    app.jinja_env.globals['csrf_token'] = csrf_token

    @app.before_request
    def secure_request():
        g.user = None
        g.private_response = request.blueprint in ('auth', 'tasks') or (
            request.endpoint == 'guide' and bool(session.get('auth_token'))
        )
        if app.config['TIMEBANK_TIMING'] and request.endpoint not in ('static', 'favicon'):
            g.request_id = token_hex(8)
            g.request_started = perf_counter()
        protect_csrf()

    @app.after_request
    def response_headers(response):
        if g.get('private_response'):
            response.headers['Cache-Control'] = 'no-store'
        if 'request_id' in g:
            response.headers['X-Request-ID'] = g.request_id
        if 'request_started' in g:
            elapsed = (perf_counter() - g.request_started) * 1000
            response.headers['Server-Timing'] = f'app;dur={elapsed:.2f}'
            app.logger.info('Request endpoint=%s status=%d request_id=%s elapsed_ms=%.2f',
                            request.endpoint, response.status_code, g.request_id, elapsed)
        return response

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

    @app.cli.command('init-task-discovery')
    @click.option('--offline', is_flag=True, help='Confirm that all Flask and expiry worker processes are stopped.')
    def init_task_discovery(offline):
        """Create keyword and live-task indexes and reconcile the development cache."""
        if db.name != 'timebank_db':
            raise click.ClickException('Task discovery initialization requires timebank_db.')
        if not offline:
            raise click.ClickException('Stop Flask and the expiry worker, then rerun with --offline.')
        try:
            copied, removed = initialize_discovery()
        except PyMongoError as error:
            raise click.ClickException(f'Task discovery initialization failed ({type(error).__name__}).') from None
        click.echo(f'Refreshed {copied} live tasks and removed {removed} stale cache entries.')

    @app.cli.command('init-performance')
    def init_performance():
        """Create session cleanup and the two default My Tasks history indexes."""
        if db.name == 'timebank':
            raise click.ClickException('Select the intended development database first.')
        try:
            auth_sessions.create_index('expires_at', expireAfterSeconds=0)
            for owner in ('creator_id', 'acceptor_id'):
                tasks_collection.create_index([(owner, 1), ('created_at', -1), ('_id', -1)])
        except PyMongoError as error:
            raise click.ClickException(f'Index initialization failed ({type(error).__name__}).') from None
        click.echo('Session and task history indexes are ready.')

    @app.route('/')
    def home():
        return redirect(url_for('auth.login'))

    @app.get('/guide')
    def guide():
        current_account()
        return render_template('guide.html')

    @app.get('/favicon.ico')
    def favicon():
        return app.send_static_file('timebank.svg')

    @app.errorhandler(HTTPException)
    def render_http_error(problem):
        response = problem.get_response()
        response.set_data(render_template('error.html', problem=problem))
        return response

    app.register_blueprint(auth_bp)
    app.register_blueprint(task_bp)

    return app


app = create_app()


if __name__ == '__main__':
    app.run(debug=app.debug)
