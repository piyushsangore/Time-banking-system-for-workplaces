from datetime import datetime, timedelta, timezone
from functools import wraps
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from flask import abort, flash, g, redirect, request, session, url_for
from pymongo import timeout
from pymongo.errors import PyMongoError

from database import READ_TIMEOUT, auth_sessions, users_collection
from diagnostics import log_database_failure


SESSION_LIFETIME = timedelta(hours=12)


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = token_urlsafe(32)
    return session['csrf_token']


def protect_csrf():
    if request.endpoint is None or request.method in ('GET', 'HEAD', 'OPTIONS'):
        return
    expected = session.get('csrf_token')
    supplied = request.form.get('csrf_token', '')
    if not expected or not compare_digest(expected.encode(), supplied.encode()):
        abort(400, description='Invalid form token. Reload the page and try again.')


def session_key(token):
    return sha256(token.encode()).hexdigest()


def revoke_session():
    if token := session.get('auth_token'):
        with timeout(READ_TIMEOUT):
            auth_sessions.delete_one({'_id': session_key(token)})


def start_session(user_id):
    revoke_session()
    session.clear()
    token = token_urlsafe(32)
    with timeout(READ_TIMEOUT):
        auth_sessions.insert_one({
            '_id': session_key(token),
            'user_id': user_id,
            'expires_at': datetime.now(timezone.utc) + SESSION_LIFETIME,
        })
    session['auth_token'] = token


def current_account():
    g.user = None
    if token := session.get('auth_token'):
        try:
            with timeout(READ_TIMEOUT), auth_sessions.aggregate([
                {'$match': {'_id': session_key(token), 'expires_at': {'$gt': datetime.now(timezone.utc)}}},
                {'$lookup': {
                    'from': users_collection.name, 'localField': 'user_id', 'foreignField': '_id',
                    'pipeline': [{'$project': {'name': 1, 'credits': 1}}], 'as': 'account',
                }},
                {'$unwind': '$account'},
                {'$replaceWith': '$account'},
            ]) as accounts:
                g.user = next(accounts, None)
        except PyMongoError as error:
            log_database_failure('verify-session', error)
            abort(503, description='Could not verify your account. Please try again later.')
    return g.user


def login_required(view):
    @wraps(view)
    def authenticated(*args, **kwargs):
        if current_account() is None:
            session.clear()
            if request.accept_mimetypes.best == 'application/json':
                return {'error': 'Please log in to continue.'}, 401
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('auth.login'))
        if request.method in ('GET', 'HEAD'):
            with timeout(READ_TIMEOUT):
                return view(*args, **kwargs)
        return view(*args, **kwargs)
    return authenticated
