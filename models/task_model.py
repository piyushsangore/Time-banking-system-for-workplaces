from datetime import datetime, timezone
import re

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from database import live_tasks_cache, run_transaction, tasks_collection, users_collection
from models.credit_model import record_credit

from models.task_discovery import (
    BSON_DEADLINE, CACHEABLE, CACHE_FIELDS, FUTURE_DEADLINE, KeywordCountError, KeywordWriteConflict,
    after_position, cache_projection, decrement_live_keyword_counts, normalize_keywords, record_keyword_use,
)


MAX_DURATION_MINUTES = 2**53 - 1


def task_user_references(user_id):
    oid = ObjectId(user_id)
    return [oid, re.compile(f'^{oid}$', re.IGNORECASE)]


class TaskCreditError(Exception):
    """A task or balance does not allow the requested transaction."""


def _positive_credits(value) -> int:
    message = 'Credits must be a positive whole number within the supported range.'
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise TaskCreditError(message)
    try:
        credits = int(value)
    except ValueError:
        raise TaskCreditError(message) from None
    if not 0 < credits <= 2**63 - 1:
        raise TaskCreditError(message)
    return credits


class TaskModel:
    @staticmethod
    def _to_object_id(value):
        return ObjectId(value) if isinstance(value, str) else value

    @classmethod
    def create_task(
        cls,
        creator_id,
        title: str,
        description: str,
        credits: int | str | None,
        duration,
        deadline: datetime,
        keywords=(),
    ):
        if len(keywords) > 5:
            raise TaskCreditError('Select at most five keywords.')
        try:
            selected = normalize_keywords(keywords)
        except ValueError as error:
            raise TaskCreditError(str(error)) from None
        creator_oid = cls._to_object_id(creator_id)
        credits = _positive_credits(credits)
        if isinstance(duration, str) and duration.isascii() and duration.isdecimal() and len(duration) <= 16:
            duration = int(duration)
        if (isinstance(duration, bool) or not isinstance(duration, int)
                or not 1 <= duration <= MAX_DURATION_MINUTES):
            raise TaskCreditError('Enter a positive whole-number duration in minutes.')
        now = datetime.now(timezone.utc)
        if deadline.utcoffset() is None or deadline <= now:
            raise TaskCreditError('Choose a deadline in the future.')
        task_doc = {
            '_id': ObjectId(),
            'creator_id': creator_oid,
            'title': title,
            'description': description,
            'credits': credits,
            'duration': duration,
            'deadline': deadline.astimezone(timezone.utc),
            'acceptor_id': None,
            'status': 'live',
            'created_at': now,
            'keywords': list(selected),
        }

        def post(session):
            account = users_collection.find_one_and_update(
                {'_id': creator_oid, 'credits': {'$gte': credits}},
                {'$inc': {'credits': -credits}, '$push': {'created_tasks': task_doc['_id']}},
                projection={'credits': 1}, return_document=ReturnDocument.AFTER, session=session,
            )
            if not account:
                raise TaskCreditError('You do not have enough credits to post this task.')
            tasks_collection.insert_one(task_doc, session=session)
            live_tasks_cache.insert_one(cache_projection(task_doc), session=session)
            record_keyword_use(selected, session)
            record_credit(creator_oid, task_doc['_id'], 'task_posted', -credits, account['credits'], session)

        # A duplicate-key race during keyword creation can abort a transaction without a retry label.
        for attempt in range(len(selected) + 1):
            try:
                run_transaction(post)
                return task_doc
            except KeywordWriteConflict:
                if attempt == len(selected):
                    raise
            except KeywordCountError as error:
                raise TaskCreditError(str(error)) from None

    @staticmethod
    def live_query(viewer_id, field='created_at', *, keywords=(), match='all'):
        query = {
            'creator_id': {'$nin': [*task_user_references(viewer_id), None]},
            '$expr': FUTURE_DEADLINE,
        }
        if keywords:
            query['keywords'] = {'$all' if match == 'all' else '$in': list(keywords)}
        if field == 'duration':
            query['duration'] = {'$type': ['int', 'long'], '$gt': 0}
        return query

    @classmethod
    def get_live_tasks(cls, viewer_id, field='created_at', direction=-1, *, keywords=(), match='all', after=None):
        query = cls.live_query(viewer_id, field, keywords=keywords, match=match)
        query.update(after_position(field, direction, after))
        return live_tasks_cache.find(query, {'description': 0}).sort([(field, direction), ('_id', direction)]).limit(21)

    @classmethod
    def accept_task(cls, task_id, acceptor_id):
        task_oid = cls._to_object_id(task_id)
        acceptor_oid = cls._to_object_id(acceptor_id)

        def accept(session):
            task = tasks_collection.find_one_and_update(
                {
                    '_id': task_oid,
                    'status': 'live',
                    'acceptor_id': None,
                    'creator_id': {'$nin': [*task_user_references(acceptor_oid), None]},
                    '$expr': FUTURE_DEADLINE,
                },
                {'$set': {'acceptor_id': acceptor_oid, 'status': 'accepted'}},
                return_document=ReturnDocument.AFTER, session=session,
            )
            if task:
                cls._remove_live_task(task, session)
            return task

        return run_transaction(accept)

    @classmethod
    def complete_task(cls, task_id, creator_id):
        task_oid = cls._to_object_id(task_id)

        def complete(session):
            task = tasks_collection.find_one({'_id': task_oid}, session=session)
            if not task:
                raise TaskCreditError('Task not found.')
            if str(task.get('creator_id')).lower() != str(creator_id).lower():
                raise TaskCreditError('Only the task creator can mark it completed.')
            if task.get('status') != 'accepted':
                raise TaskCreditError('Only accepted tasks can be marked as completed.')

            result = tasks_collection.update_one(
                {'_id': task_oid, 'status': 'accepted', 'creator_id': task['creator_id']},
                {'$set': {'status': 'completed'}},
                session=session,
            )
            if not result.matched_count:
                raise TaskCreditError('Task is no longer available to complete.')
            cls._credit_user(task.get('acceptor_id'), task, 'task_completed', session)
            live_tasks_cache.delete_one({'_id': task_oid}, session=session)

        run_transaction(complete)

    @classmethod
    def cancel_task(cls, task_id, creator_id):
        creator_oid = cls._to_object_id(creator_id)
        eligible = {
            '_id': cls._to_object_id(task_id),
            'creator_id': {'$in': task_user_references(creator_oid)},
            'status': 'live',
            'acceptor_id': None,
            '$expr': BSON_DEADLINE,
        }

        def cancel(session):
            status = {'$cond': [{'$lte': ['$deadline', '$$NOW']}, 'expired', 'cancelled']}
            task = cls._refund_task(eligible, status, session)
            if not task:
                raise TaskCreditError('Only the creator can cancel an eligible live task.')
            return task['status']

        return run_transaction(cancel)

    @classmethod
    def mark_incomplete(cls, task_id, creator_id):
        creator_oid = cls._to_object_id(creator_id)
        eligible = {
            '_id': cls._to_object_id(task_id),
            'creator_id': {'$in': task_user_references(creator_oid)},
            'status': 'accepted',
            'acceptor_id': {'$nin': [None, '']},
            '$expr': {'$and': [BSON_DEADLINE, {'$lte': ['$deadline', '$$NOW']}]},
        }

        def incomplete(session):
            if not cls._refund_task(eligible, 'incomplete', session):
                raise TaskCreditError('Only the creator can mark an overdue accepted task incomplete.')

        run_transaction(incomplete)

    @classmethod
    def expire_old_tasks(cls, now, *, after=None, batch_size=50):
        overdue = {'status': 'live', 'deadline': {'$lte': now}, '$expr': BSON_DEADLINE}
        candidates = list(live_tasks_cache.find(
            {'deadline': {'$lte': now}, **after_position('deadline', 1, after)}, {'deadline': 1},
        ).sort([('deadline', 1), ('_id', 1)]).limit(batch_size))

        def expire(task_id, session):
            if cls._refund_task({**overdue, '_id': task_id}, 'expired', session):
                return
            source = tasks_collection.find_one({**CACHEABLE, '_id': task_id}, CACHE_FIELDS, session=session)
            if source:
                live_tasks_cache.replace_one({'_id': task_id}, cache_projection(source), session=session)
            else:
                live_tasks_cache.delete_one({'_id': task_id}, session=session)

        failed = 0
        for candidate in candidates:
            try:
                run_transaction(lambda session: expire(candidate['_id'], session))
            except (TaskCreditError, PyMongoError):
                failed += 1

        if len(candidates) < batch_size:
            return None, failed
        last = candidates[-1]
        return (last['deadline'], last['_id']), failed

    @classmethod
    def _refund_task(cls, filters, status, session):
        task = tasks_collection.find_one_and_update(
            filters,
            [{'$set': {'status': status}}],
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        if task:
            cls._credit_user(task.get('creator_id'), task, f"task_{task['status']}", session)
            if filters['status'] == 'live':
                cls._remove_live_task(task, session)
            else:
                live_tasks_cache.delete_one({'_id': task['_id']}, session=session)
        return task

    @staticmethod
    def _remove_live_task(task, session):
        try:
            decrement_live_keyword_counts(task.get('keywords') or (), session)
        except KeywordCountError as error:
            raise TaskCreditError(str(error)) from None
        live_tasks_cache.delete_one({'_id': task['_id']}, session=session)

    @classmethod
    def _credit_user(cls, recipient_id, task, transaction_type, session):
        try:
            user_id = cls._to_object_id(recipient_id)
        except InvalidId:
            raise TaskCreditError('The account for this credit transfer is invalid.') from None
        if not isinstance(user_id, ObjectId):
            raise TaskCreditError('The account for this credit transfer is invalid.')

        amount = _positive_credits(task.get('credits'))
        account = users_collection.find_one_and_update(
            {'_id': user_id}, {'$inc': {'credits': amount}},
            projection={'credits': 1}, return_document=ReturnDocument.AFTER, session=session,
        )
        if not account:
            raise TaskCreditError('The account for this credit transfer no longer exists.')
        record_credit(user_id, task['_id'], transaction_type, amount, account['credits'], session)
