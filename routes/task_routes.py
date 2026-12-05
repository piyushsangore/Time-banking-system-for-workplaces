from datetime import datetime, timedelta, timezone
import re

from bson.errors import InvalidId
from bson.objectid import ObjectId
from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for
from pymongo.errors import PyMongoError

from database import credit_transactions, keywords_collection, live_tasks_cache, tasks_collection, users_collection
from diagnostics import log_database_failure
from models.task_discovery import (
    BSON_DEADLINE, FUTURE_DEADLINE, KEYWORD_RANK, LIVE_KEYWORDS, keyword_text, normalize_keyword, normalize_keywords,
)
from models.task_model import MAX_DURATION_MINUTES, TaskCreditError, TaskModel, task_user_references
from pagination import get_page, list_query, page_options, return_to_list
from security import login_required


task_bp = Blueprint('tasks', __name__)

BROWSE_SORTS = {
    'newest': ('created_at', -1, 'Date posted: Newest first'),
    'oldest': ('created_at', 1, 'Date posted: Oldest first'),
    'credits-low': ('credits', 1, 'Credits: Low to high'),
    'credits-high': ('credits', -1, 'Credits: High to low'),
    'deadline-early': ('deadline', 1, 'Expiry: Earliest first'),
    'deadline-late': ('deadline', -1, 'Expiry: Latest first'),
    'duration-increasing': ('duration', 1, 'Duration: Increasing'),
    'duration-decreasing': ('duration', -1, 'Duration: Decreasing'),
}
HISTORY_STATUSES = {
    'created': ('all', 'live', 'accepted', 'overdue', 'completed', 'cancelled', 'expired', 'incomplete'),
    'accepted': ('all', 'accepted', 'overdue', 'completed', 'incomplete'),
}
KEYWORD_PAGE_SIZE = 20
MAX_KEYWORD_OFFSET = 5000


def keyword_labels(keys):
    return {
        option['_id']: option['display_name']
        for option in keywords_collection.find({'_id': {'$in': list(keys)}}, {'display_name': 1})
    } if keys else {}


@task_bp.get('/tasks/<task_id>/description')
@login_required
def task_description(task_id):
    if not ObjectId.is_valid(task_id):
        return {'error': 'This task description is unavailable.'}, 404
    references = task_user_references(g.user['_id'])
    try:
        task = tasks_collection.find_one({
            '_id': ObjectId(task_id),
            '$or': [
                {'creator_id': {'$in': references}},
                {'acceptor_id': {'$in': references}},
                {'creator_id': {'$nin': [*references, None]}, 'status': 'live',
                 'acceptor_id': None, '$expr': FUTURE_DEADLINE},
            ],
        }, {'description': 1})
    except PyMongoError as error:
        log_database_failure('task-description', error)
        return {'error': 'Descriptions are temporarily unavailable. Try again.'}, 503
    if task is None:
        return {'error': 'This task description is unavailable.'}, 404
    return {'description': task.get('description') or ''}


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
        return render_template('post_task.html', user=user, max_duration=MAX_DURATION_MINUTES)

    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    duration = request.form.get('duration', '').strip()
    deadline_str = request.form.get('deadline', '').strip()

    if not title or not description:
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
            keywords=request.form.getlist('keywords'),
        )
    except TaskCreditError as error:
        flash(str(error), 'danger')
        return redirect(url_for('tasks.post_task'))
    except PyMongoError as error:
        log_database_failure('post-task', error)
        flash('Could not confirm the task was posted. Check My Tasks before retrying.', 'danger')
        return redirect(url_for('tasks.post_task'))

    flash('Task posted successfully!', 'success')
    return redirect(url_for('tasks.dashboard'))


@task_bp.get('/tasks/keywords')
@login_required
def keyword_options():
    try:
        if (exact := request.args.get('exact')) is not None:
            key, display = normalize_keyword(exact)
            option = keywords_collection.find_one({'_id': key}, {'display_name': 1})
            return jsonify(option or {'_id': key, 'display_name': display})
        phrase = keyword_text(request.args.get('q', '')).casefold()
        offset = int(request.args.get('offset', '0'))
        if len(phrase) > 40 or not 0 <= offset <= MAX_KEYWORD_OFFSET:
            raise ValueError('The keyword search or page value is invalid.')
        query = {'_id': {'$regex': re.escape(phrase)}} if phrase else {}
        browse = request.args.get('live') == '1'
        projection = {'display_name': 1}
        if browse:
            query.update(LIVE_KEYWORDS)
            projection['live_task_count'] = 1
        options = list(keywords_collection.find(query, projection)
                       .sort(KEYWORD_RANK).skip(offset).limit(KEYWORD_PAGE_SIZE + 1))
        next_offset = offset + KEYWORD_PAGE_SIZE
        return jsonify(options=options[:KEYWORD_PAGE_SIZE],
                       next_offset=next_offset if len(options) > KEYWORD_PAGE_SIZE and next_offset <= MAX_KEYWORD_OFFSET else None)
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except PyMongoError as error:
        log_database_failure('keywords', error)
        return jsonify(error='Keywords are temporarily unavailable.'), 503


@task_bp.route('/browse-tasks')
@task_bp.get('/tasks/browse')
@login_required
def browse_tasks():
    options = page_options()
    sorting = request.args.get('sort', 'newest')
    matching = request.args.get('match', 'all')
    if sorting not in BROWSE_SORTS or matching not in ('all', 'any'):
        abort(400, description='Invalid task sort or matching option.')
    field, direction, _ = BROWSE_SORTS[sorting]
    after = None
    try:
        selected = normalize_keywords(request.args.getlist('keywords'))
        if cursor := request.args.get('after'):
            raw, task_id = cursor.rsplit('|', 1)
            if field in ('credits', 'duration'):
                value = int(raw)
                if not -(2**63) <= value < 2**63:
                    raise ValueError
            else:
                value = datetime.fromisoformat(raw)
                if value.utcoffset() is None:
                    raise ValueError
                value = value.astimezone(timezone.utc)
            after = value, ObjectId(task_id)
    except (ValueError, InvalidId, OverflowError):
        abort(400, description='Invalid task filters or page position.')

    pagination = None
    has_next = False
    try:
        viewer = g.user['_id']
        if after:
            # Old bookmarks still use the indexed sort-value cursor.
            tasks = list(TaskModel.get_live_tasks(viewer, field, direction, keywords=selected, match=matching, after=after))
            has_next = len(tasks) > 20
            tasks = tasks[:20]
        else:
            tasks, pagination = get_page(
                live_tasks_cache, TaskModel.live_query(viewer, field, keywords=selected, match=matching),
                [(field, direction), ('_id', direction)], options, {'description': 0},
            )
        creator_ids = {ObjectId(task['creator_id']) for task in tasks if ObjectId.is_valid(task.get('creator_id'))}
        names = {
            user['_id']: user.get('name')
            for user in users_collection.find({'_id': {'$in': list(creator_ids)}}, {'name': 1})
        } if creator_ids else {}
        keyword_ids = set(selected) | {key for task in tasks for key in task['keywords']}
        labels = keyword_labels(keyword_ids)
    except PyMongoError as error:
        log_database_failure('browse-tasks', error)
        return render_template('browse_tasks.html', browse_unavailable=True), 503

    for task in tasks:
        creator_id = task.get('creator_id')
        task['creator_name'] = names.get(ObjectId(creator_id)) if ObjectId.is_valid(creator_id) else None

    filters = {'sort': sorting, 'match': matching, 'keywords': list(selected), 'per_page': options[1]}
    next_url = None
    if has_next:
        last = tasks[-1]
        key = last[field] if field in ('credits', 'duration') else last[field].isoformat()
        next_url = url_for('tasks.browse_tasks', **filters, after=f"{key}|{last['_id']}")
    return render_template(
        'browse_tasks.html', tasks=tasks, sorts=BROWSE_SORTS, sorting=sorting, matching=matching,
        selected={key: labels.get(key, display) for key, display in selected.items()},
        labels=labels, next_url=next_url, first_url=url_for('tasks.browse_tasks', **filters) if after else None,
        pagination=pagination, filters=filters, return_query=list_query(filters, pagination),
    )


@task_bp.post('/accept-task/<task_id>')
@login_required
def accept_task(task_id):
    try:
        task = TaskModel.accept_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task ID.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError as error:
        log_database_failure('accept-task', error)
        flash('Could not confirm acceptance. Check My Tasks before retrying.', 'danger')
    else:
        if task:
            flash('Task accepted successfully.', 'success')
        else:
            flash('This task is overdue or no longer available for you to accept.', 'warning')
    return return_to_list('tasks.browse_tasks')


@task_bp.post('/complete-task/<task_id>')
@login_required
def complete_task(task_id):
    try:
        TaskModel.complete_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task id.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError as error:
        log_database_failure('complete-task', error)
        flash('Could not confirm completion. Check the task status before retrying.', 'danger')
    else:
        flash('Task completed and credits transferred.', 'success')
    return return_to_list('tasks.my_tasks')


@task_bp.post('/cancel-task/<task_id>')
@login_required
def cancel_task(task_id):
    try:
        status = TaskModel.cancel_task(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task id.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError as error:
        log_database_failure('cancel-task', error)
        flash('Could not confirm cancellation. Check the task status before retrying.', 'danger')
    else:
        if status == 'expired':
            flash('Task deadline passed. The reserved credits were refunded on expiry.', 'success')
        else:
            flash('Task cancelled and reserved credits refunded.', 'success')
    return return_to_list('tasks.my_tasks')


@task_bp.post('/incomplete-task/<task_id>')
@login_required
def mark_incomplete(task_id):
    try:
        TaskModel.mark_incomplete(task_id, g.user['_id'])
    except InvalidId:
        flash('Invalid task ID.', 'danger')
    except TaskCreditError as error:
        flash(str(error), 'warning')
    except PyMongoError as error:
        log_database_failure('incomplete-task', error)
        flash('Could not confirm the refund. Check the task status before retrying.', 'danger')
    else:
        flash('Task marked incomplete. Reserved credits refunded. No helper reward was paid.', 'success')
    return return_to_list('tasks.my_tasks')


@task_bp.get('/tasks/mine')
@login_required
def my_tasks():
    options = page_options()
    category = request.args.get('category', 'created')
    status = request.args.get('status', 'all')
    sorting = request.args.get('sort', 'newest')
    if category not in HISTORY_STATUSES or status not in HISTORY_STATUSES[category] or sorting not in BROWSE_SORTS:
        abort(400, description='Choose a supported task category, status and sort order.')
    try:
        selected = normalize_keywords(request.args.getlist('keywords'))
    except ValueError:
        abort(400, description='Invalid task keywords.')
    now = datetime.now(timezone.utc)
    field, direction, _ = BROWSE_SORTS[sorting]
    owner = 'creator_id' if category == 'created' else 'acceptor_id'
    query = {owner: {'$in': task_user_references(g.user['_id'])}}
    overdue = {'deadline': {'$lte': now}, '$expr': BSON_DEADLINE}
    if status == 'overdue':
        query.update(status='accepted', **overdue)
    elif status == 'accepted':
        query.update(status='accepted', **{'$nor': [overdue]})
    elif status != 'all':
        query['status'] = status
    if field in ('credits', 'duration'):
        query[field] = {'$type': ['int', 'long'], '$gt': 0}
    if selected:
        query['keywords'] = {'$all': list(selected)}
    try:
        tasks, pagination = get_page(
            tasks_collection, query, [(field, direction), ('_id', direction)], options,
            {name: 1 for name in ('title', 'credits', 'duration', 'status', 'deadline')},
        )
        labels = keyword_labels(selected)
    except PyMongoError as error:
        log_database_failure('my-tasks', error)
        abort(503, description='My Tasks is temporarily unavailable. Please try again later.')
    for task in tasks:
        deadline = task.get('deadline')
        task['overdue'] = task.get('status') == 'accepted' and isinstance(deadline, datetime) and deadline <= now

    filters = {'category': category, 'status': status, 'sort': sorting, 'keywords': list(selected), 'per_page': options[1]}
    return render_template(
        'my_tasks.html', tasks=tasks, category=category, status=status, statuses=HISTORY_STATUSES[category],
        sorts=BROWSE_SORTS, sorting=sorting, selected={key: labels.get(key, text) for key, text in selected.items()},
        filters=filters, pagination=pagination, return_query=list_query(filters, pagination),
    )


@task_bp.get('/credits/history')
@login_required
def credit_history():
    options = page_options()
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
    pagination = None
    next_page = None
    order = [('created_at', -1), ('_id', -1)]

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

        if cursor is not None:
            page_size = 20
            entries = list(credit_transactions.find(query).sort(order).limit(page_size + 1))
            next_page = entries[page_size - 1]['_id'] if len(entries) > page_size else None
            entries = entries[:page_size]
        else:
            entries, pagination = get_page(credit_transactions, query, order, options)
        references = task_user_references(user_id)
        task_ids = {entry['task_id'] for entry in entries if entry['task_id'] is not None}
        titles = {
            task['_id']: task.get('title')
            for task in tasks_collection.find({
                '_id': {'$in': list(task_ids)},
                '$or': [{'creator_id': {'$in': references}}, {'acceptor_id': {'$in': references}}],
            }, {'title': 1})
        } if task_ids else {}
    except PyMongoError as error:
        log_database_failure('credit-history', error)
        abort(503, description='Credit history is temporarily unavailable. Please try again later.')

    return render_template(
        'credit_history.html', user=g.user, entries=entries,
        filters=filters, selection=selection, next_page=next_page, titles=titles, pagination=pagination,
        page_filters={'filter': selection, 'per_page': options[1]},
    )
