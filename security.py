from functools import wraps
from secrets import compare_digest, token_urlsafe

from bson import ObjectId
from flask import abort, flash, g, redirect, request, session, url_for
from pymongo.errors import PyMongoError

from database import users_collection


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


def login_required(view):
    @wraps(view)
    def authenticated(*args, **kwargs):
        user_id = session.get('user_id')
        g.user = None
        if ObjectId.is_valid(user_id):
            try:
                g.user = users_collection.find_one(
                    {'_id': ObjectId(user_id)}, {'name': 1, 'credits': 1},
                )
            except PyMongoError:
                abort(503, description='Could not verify your account. Please try again later.')
        if g.user is None:
            session.clear()
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return authenticated
