import re

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from pymongo.errors import PyMongoError

from models.user_model import UserModel
from security import login_required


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
        if UserModel.find_user_by_email(email):
            flash('An account with this email already exists.', 'danger')
            return redirect(url_for('auth.register'))
        user = UserModel.create_user(name=name, email=email, password=password)
    except PyMongoError:
        flash('Could not confirm registration. Try signing in before registering again.', 'danger')
        return redirect(url_for('auth.register'))

    session.clear()
    session['user_id'] = str(user._id)
    flash('Registration successful.', 'success')

    return redirect(url_for('tasks.dashboard'))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method != 'POST':
        return render_template('login.html')

    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')

    if not email or not password:
        flash('Email and password are required.', 'danger')
        return redirect(url_for('auth.login'))

    try:
        user = UserModel.find_user_by_email(email)
    except PyMongoError:
        abort(503, description='Sign-in is temporarily unavailable. Please try again later.')
    if not user or len(password.encode('utf-8')) > 72 or not user.verify_password(password):
        flash('Invalid email or password.', 'danger')
        return redirect(url_for('auth.login'))

    session.clear()
    session['user_id'] = str(user._id)
    return redirect(url_for('tasks.dashboard'))


@auth_bp.post('/logout')
@login_required
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
