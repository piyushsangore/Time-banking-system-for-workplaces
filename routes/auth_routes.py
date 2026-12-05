import re

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from pymongo import timeout
from pymongo.errors import PyMongoError

from database import READ_TIMEOUT
from diagnostics import log_database_failure
from models.user_model import UserModel
from security import login_required, revoke_session, start_session


auth_bp = Blueprint('auth', __name__)

EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method != 'POST':
        return render_template('register.html')

    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')
    confirm_password = request.form.get('confirm_password', '')

    if not name or not email or not password:
        flash('Name, email, and password are required.', 'danger')
        return redirect(url_for('auth.register'))

    if not EMAIL_PATTERN.match(email):
        flash('Please enter a valid email address.', 'danger')
        return redirect(url_for('auth.register'))

    if password != confirm_password:
        flash('Password and Confirm Password must match.', 'danger')
        return redirect(url_for('auth.register'))

    if len(password.encode('utf-8')) > 72:
        flash('Choose a password of at most 72 UTF-8 bytes.', 'danger')
        return redirect(url_for('auth.register'))

    try:
        with timeout(READ_TIMEOUT):
            if UserModel.find_user_by_email(email):
                flash('An account with this email already exists.', 'danger')
                return redirect(url_for('auth.register'))
        user = UserModel.create_user(name=name, email=email, password=password)
        start_session(user._id)
    except PyMongoError as error:
        log_database_failure('register', error)
        flash('Could not confirm registration. Try signing in before registering again.', 'danger')
        return redirect(url_for('auth.register'))

    flash('Registration successful.', 'success')

    return redirect(url_for('tasks.dashboard'))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method != 'POST':
        return render_template('login.html', signed_out=session.pop('signed_out', False))

    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')

    if not email or not password:
        flash('Email and password are required.', 'danger')
        return redirect(url_for('auth.login'))

    try:
        with timeout(READ_TIMEOUT):
            user = UserModel.find_user_by_email(email)
    except PyMongoError as error:
        log_database_failure('sign-in', error)
        abort(503, description='Sign-in is temporarily unavailable. Please try again later.')
    if not user or len(password.encode('utf-8')) > 72 or not user.verify_password(password):
        flash('Invalid email or password.', 'danger')
        return redirect(url_for('auth.login'))

    try:
        start_session(user._id)
    except PyMongoError as error:
        log_database_failure('create-session', error)
        abort(503, description='Sign-in is temporarily unavailable. Please try again later.')
    return redirect(url_for('tasks.dashboard'))


@auth_bp.post('/logout')
@login_required
def logout():
    try:
        revoke_session()
    except PyMongoError as error:
        log_database_failure('revoke-session', error)
        abort(503, description='Could not confirm sign-out. Please try again.')
    session.clear()
    session['signed_out'] = True
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
