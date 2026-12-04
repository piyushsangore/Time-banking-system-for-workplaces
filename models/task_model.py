from datetime import datetime, timezone
import re

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from database import run_transaction, tasks_collection, users_collection
from models.credit_model import record_credit


BSON_DEADLINE = {'$eq': [{'$type': '$deadline'}, 'date']}
FUTURE_DEADLINE = {'$and': [BSON_DEADLINE, {'$gt': ['$deadline', '$$NOW']}]}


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
    ):
        creator_oid = cls._to_object_id(creator_id)
        credits = _positive_credits(credits)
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
            record_credit(creator_oid, task_doc['_id'], 'task_posted', -credits, account['credits'], session)

        run_transaction(post)
        return task_doc

    @staticmethod
    def get_live_tasks(viewer_id):
        return tasks_collection.find({
            'status': 'live',
            'acceptor_id': None,
            'creator_id': {'$nin': [*task_user_references(viewer_id), None]},
            '$expr': FUTURE_DEADLINE,
        })

    @classmethod
    def accept_task(cls, task_id, acceptor_id):
        acceptor_oid = cls._to_object_id(acceptor_id)
        return tasks_collection.find_one_and_update(
            {
                '_id': cls._to_object_id(task_id),
                'status': 'live',
                'acceptor_id': None,
                'creator_id': {'$nin': [*task_user_references(acceptor_oid), None]},
                '$expr': FUTURE_DEADLINE,
            },
            {'$set': {'acceptor_id': acceptor_oid, 'status': 'accepted'}},
            return_document=ReturnDocument.AFTER,
        )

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
    def expire_old_tasks(cls, now, *, after_id=None, batch_size=50):
        overdue = {'status': 'live', 'deadline': {'$lte': now}, '$expr': BSON_DEADLINE}
        candidates = dict(overdue)
        if after_id is not None:
            candidates['_id'] = {'$gt': after_id}
        tasks = list(tasks_collection.find(candidates, {'_id': 1}).sort('_id').limit(batch_size))

        failed = 0
        for task in tasks:
            try:
                run_transaction(lambda session: cls._refund_task(
                    {**overdue, '_id': task['_id']}, 'expired', session,
                ))
            except (TaskCreditError, PyMongoError):
                failed += 1

        next_id = tasks[-1]['_id'] if len(tasks) == batch_size else None
        return next_id, failed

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
        return task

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
