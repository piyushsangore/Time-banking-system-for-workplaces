from datetime import datetime, timedelta, timezone

from bson.errors import InvalidId
from bson.objectid import ObjectId
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from pymongo.errors import PyMongoError

from database import credit_transactions, tasks_collection, users_collection
from models.task_model import TaskCreditError, TaskModel, task_user_references
from security import login_required


task_bp = Blueprint('tasks', __name__)


@task_bp.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=g.user)


@task_bp.route('/post-task', methods=['GET', 'POST'])
@task_bp.route('/tasks/post', methods=['GET', 'POST'])
@login_required
def post_task():
    user = g.user

    if request.method != 'POST':
        return render_template('post_task.html', user=user)

    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    duration = request.form.get('duration', '').strip()
    deadline_str = request.form.get('deadline', '').strip()

    if not title or not description or not duration:
        flash('All fields are required.', 'danger')
        return redirect(url_for('tasks.post_task'))

    try:
        offset = int(request.form.get('deadline_offset', ''))
        if not -14 * 60 <= offset <= 14 * 60:
            raise ValueError
        local_deadline = datetime.strptime(deadline_str, '%Y-%m-%dT%H:%M')
        deadline = local_deadline.replace(tzinfo=timezone(timedelta(minutes=-offset))).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        flash('Enter a valid deadline and browser timezone.', 'danger')
        return redirect(url_for('tasks.post_task'))

    try:
        TaskModel.create_task(
            creator_id=user['_id'],
            title=title,
            description=description,
            credits=request.form.get('credits'),
            duration=duration,
            deadline=deadline,
        )
    except TaskCreditError as error:
        flash(str(error), 'danger')
        return redirect(url_for('tasks.post_task'))
    except PyMongoError:
        flash('Could not confirm the task was posted. Check My Tasks before retrying.', 'danger')
        return redirect(url_for('tasks.post_task'))

    flash('Task posted successfully!', 'success')
    return redirect(url_for('tasks.dashboard'))


@task_bp.route('/browse-tasks')
@task_bp.get('/tasks/browse')
@login_required
def browse_tasks():
    try:
        tasks = list(TaskModel.get_live_tasks(g.user['_id']))
        creator_ids = {ObjectId(task['creator_id']) for task in tasks if ObjectId.is_valid(task.get('creator_id'))}
        names = {
            user['_id']: user.get('name')
            for user in users_collection.find({'_id': {'$in': list(creator_ids)}}, {'name': 1})
        } if creator_ids else {}
    except PyMongoError:
        return render_template('browse_tasks.html', browse_unavailable=True), 503

    for task in tasks:
        creator_id = task.get('creator_id')
        task['creator_name'] = names.get(ObjectId(creator_id)) if ObjectId.is_valid(creator_id) else None

    return render_template('browse_tasks.html', tasks=tasks)


@task_bp.post('/accept-task/<task_id>')
@login_required
def accept_task(task_id):
    try:
        task = TaskModel.accept_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task ID.', 'danger')
    except PyMongoError:
        flash('Could not confirm acceptance. Check My Tasks before retrying.', 'danger')
    else:
        if task:
            flash('Task accepted successfully.', 'success')
        else:
            flash('This task is overdue or no longer available for you to accept.', 'warning')
    return redirect(url_for('tasks.browse_tasks'))


@task_bp.post('/complete-task/<task_id>')
@login_required
def complete_task(task_id):
    try:
        TaskModel.complete_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task id.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError:
        flash('Could not confirm completion. Check the task status before retrying.', 'danger')
    else:
        flash('Task completed and credits transferred.', 'success')
    return redirect(url_for('tasks.my_tasks'))


@task_bp.post('/cancel-task/<task_id>')
@login_required
def cancel_task(task_id):
    try:
        status = TaskModel.cancel_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task id.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError:
        flash('Could not confirm cancellation. Check the task status before retrying.', 'danger')
    else:
        if status == 'expired':
            flash('Task deadline passed. The reserved credits were refunded on expiry.', 'success')
        else:
            flash('Task cancelled and reserved credits refunded.', 'success')
    return redirect(url_for('tasks.my_tasks'))


@task_bp.post('/incomplete-task/<task_id>')
@login_required
def mark_incomplete(task_id):
    try:
        TaskModel.mark_incomplete(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task ID.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError:
        flash('Could not confirm the refund. Check the task status before retrying.', 'danger')
    else:
        flash('Task marked incomplete. Reserved credits refunded. No helper reward was paid.', 'success')
    return redirect(url_for('tasks.my_tasks'))


@task_bp.get('/tasks/mine')
@login_required
def my_tasks():
    user_id = g.user['_id']
    references = task_user_references(user_id)
    created_tasks = list(tasks_collection.find({'creator_id': {'$in': references}}))
    accepted_tasks = list(tasks_collection.find({'acceptor_id': {'$in': references}}))
    now = datetime.now(timezone.utc)
    for task in created_tasks + accepted_tasks:
        deadline = task.get('deadline')
        task['overdue'] = task.get('status') == 'accepted' and isinstance(deadline, datetime) and deadline <= now

    return render_template('my_tasks.html', created_tasks=created_tasks, accepted_tasks=accepted_tasks)


@task_bp.get('/credits/history')
@login_required
def credit_history():
    filters = {
        'all': (),
        'earned': ('registration_bonus', 'task_completed'),
        'spent': ('task_posted',),
        'refunded': ('task_cancelled', 'task_expired', 'task_incomplete'),
    }
    selection = request.args.get('filter', 'all')
    if selection not in filters:
        abort(400, description='Unknown transaction filter.')

    user_id = g.user['_id']
    query = {'user_id': user_id}
    if filters[selection]:
        query['type'] = {'$in': filters[selection]}
    cursor = request.args.get('before')

    try:
        if cursor is not None:
            anchor = credit_transactions.find_one({**query, '_id': cursor}, {'created_at': 1})
            if not anchor:
                abort(400, description='Invalid transaction history page.')
            stamp = anchor['created_at']
            query['$or'] = [
                {'created_at': {'$lt': stamp}},
                {'created_at': stamp, '_id': {'$lt': cursor}},
            ]

        page_size = 20
        entries = list(credit_transactions.find(query).sort([('created_at', -1), ('_id', -1)]).limit(page_size + 1))
        next_page = entries[page_size - 1]['_id'] if len(entries) > page_size else None
        entries = entries[:page_size]
        references = task_user_references(user_id)
        task_ids = {entry['task_id'] for entry in entries if entry['task_id'] is not None}
        titles = {
            task['_id']: task.get('title')
            for task in tasks_collection.find({
                '_id': {'$in': list(task_ids)},
                '$or': [{'creator_id': {'$in': references}}, {'acceptor_id': {'$in': references}}],
            }, {'title': 1})
        } if task_ids else {}
    except PyMongoError:
        abort(503, description='Credit history is temporarily unavailable. Please try again later.')

    return render_template(
        'credit_history.html', user=g.user, entries=entries,
        filters=filters, selection=selection, next_page=next_page, titles=titles,
    )
