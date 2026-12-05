from datetime import datetime
from itertools import islice
from unicodedata import category, normalize

from pymongo import ReplaceOne, UpdateOne
from pymongo.errors import DuplicateKeyError

from database import keywords_collection, live_tasks_cache, tasks_collection


BSON_DEADLINE = {'$eq': [{'$type': '$deadline'}, 'date']}
FUTURE_DEADLINE = {'$and': [BSON_DEADLINE, {'$gt': ['$deadline', '$$NOW']}]}
CACHEABLE = {'status': 'live', 'acceptor_id': None, '$expr': BSON_DEADLINE}
CACHE_FIELDS = {key: 1 for key in (
    'creator_id', 'title', 'description', 'credits', 'duration', 'deadline', 'created_at', 'keywords',
)}
SEED_KEYWORDS = (
    'Technical', 'Non-Technical', 'Coding', 'Debugging', 'Bug', 'Report', 'Documentation',
    'Inspection', 'Design', 'Research', 'Excel', 'Data Analysis', 'Presentation',
    'Mechanical', 'Electrical', 'Management', 'Testing', 'Maintenance', 'Automation', 'Review',
)
KEYWORD_RANK = [('usage_count', -1), ('_id', 1)]
LIVE_KEYWORDS = {'live_task_count': {'$gt': 0}}


class KeywordWriteConflict(DuplicateKeyError):
    """A concurrent transaction inserted a keyword during an upsert."""


class KeywordCountError(ValueError):
    """Stored live keyword counts require offline reconciliation."""


COUNTER_ERROR = 'A live keyword count is inconsistent. Ask an administrator to reconcile task discovery.'


def keyword_text(value):
    return ' '.join(normalize('NFKC', value).split())


def normalize_keyword(value):
    display = keyword_text(value)
    key = display.casefold()
    if (not 1 <= len(key) <= 40 or not any(char.isalnum() for char in display)
            or any(not char.isalnum() and not category(char).startswith('M')
                   and char not in ' _-+#./&()' for char in display)):
        raise ValueError('Use 1–40 characters per keyword with letters, numbers, or common punctuation.')
    return key, display


def normalize_keywords(values):
    selected = {}
    for value in values:
        key, display = normalize_keyword(value)
        if key in selected:
            raise ValueError('Select each keyword only once.')
        selected[key] = display
    return selected


def record_keyword_use(selected, session):
    if not selected:
        return
    stored = keywords_collection.find({'_id': {'$in': list(selected)}}, {'live_task_count': 1}, session=session)
    for keyword in stored:
        count = keyword.get('live_task_count')
        if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count < 2**63 - 1:
            raise KeywordCountError(COUNTER_ERROR)
    for key in sorted(selected):
        try:
            keywords_collection.update_one(
                {'_id': key},
                {'$setOnInsert': {'display_name': selected[key]}, '$inc': {'usage_count': 1, 'live_task_count': 1}},
                upsert=True, session=session,
            )
        except DuplicateKeyError as error:
            if error.has_error_label('TransientTransactionError'):
                raise
            raise KeywordWriteConflict('A keyword was created concurrently.') from error


def decrement_live_keyword_counts(keywords, session):
    for key in sorted(set(keywords)):
        result = keywords_collection.update_one(
            {'_id': key, 'live_task_count': {'$gt': 0, '$type': ['int', 'long']}},
            {'$inc': {'live_task_count': -1}},
            session=session,
        )
        if not result.matched_count:
            raise KeywordCountError(COUNTER_ERROR)


def cache_projection(task):
    result = {key: task[key] for key in CACHE_FIELDS if key in task}
    result['_id'] = task['_id']
    if not isinstance(result.get('created_at'), datetime):
        result['created_at'] = task['_id'].generation_time
    try:
        result['credits'] = int(result.get('credits', 0))
    except (TypeError, ValueError, OverflowError):
        result['credits'] = 0
    if not 0 <= result['credits'] < 2**63:
        result['credits'] = 0
    if not isinstance(result.get('keywords'), list):
        result['keywords'] = []
    return result


def after_position(field, direction, position):
    if position is None:
        return {}
    value, task_id = position
    operator = '$gt' if direction == 1 else '$lt'
    return {'$or': [{field: {operator: value}}, {field: value, '_id': {operator: task_id}}]}


def reconcile_cache():
    """Refresh the live projection while Flask and the worker are stopped."""
    copied = 0
    removed = 0
    with tasks_collection.find(CACHEABLE, CACHE_FIELDS).batch_size(100) as tasks:
        while batch := list(islice(tasks, 100)):
            live_tasks_cache.bulk_write([
                ReplaceOne({'_id': task['_id']}, cache_projection(task), upsert=True) for task in batch
            ])
            copied += len(batch)
    with live_tasks_cache.find({}, {'_id': 1}).sort('_id').batch_size(100) as cached:
        while batch := list(islice(cached, 100)):
            ids = {task['_id'] for task in batch}
            valid = {task['_id'] for task in tasks_collection.find(
                {**CACHEABLE, '_id': {'$in': list(ids)}}, {'_id': 1},
            )}
            if stale := ids - valid:
                removed += live_tasks_cache.delete_many({'_id': {'$in': list(stale)}}).deleted_count
    return copied, removed


def initialize_discovery():
    for field in ('deadline', 'credits', 'created_at', 'duration'):
        live_tasks_cache.create_index([(field, 1), ('_id', 1)])
    live_tasks_cache.create_index('keywords')
    keywords_collection.create_index(KEYWORD_RANK)
    keywords_collection.create_index(KEYWORD_RANK, name='live_keyword_rank', partialFilterExpression=LIVE_KEYWORDS)
    keywords_collection.bulk_write([
        UpdateOne({'_id': name.casefold()},
                  {'$setOnInsert': {'display_name': name, 'usage_count': 0, 'live_task_count': 0}}, upsert=True)
        for name in SEED_KEYWORDS
    ])
    result = reconcile_cache()
    reconcile_live_keyword_counts()
    return result


def reconcile_live_keyword_counts():
    keywords_collection.update_many({}, {'$set': {'live_task_count': 0}})
    with tasks_collection.aggregate([
        {'$match': {'status': 'live', 'keywords': {'$type': 'array'}}},
        {'$project': {'keys': {'$setUnion': ['$keywords', []]}}},
        {'$unwind': '$keys'},
        {'$match': {'keys': {'$type': 'string'}}},
        {'$group': {'_id': '$keys', 'count': {'$sum': 1}}},
    ]) as counts:
        while batch := list(islice(counts, 100)):
            keywords_collection.bulk_write([
                UpdateOne({'_id': entry['_id']},
                          {'$set': {'live_task_count': entry['count']},
                           '$setOnInsert': {'display_name': entry['_id'], 'usage_count': 0}},
                          upsert=True)
                for entry in batch
            ])
