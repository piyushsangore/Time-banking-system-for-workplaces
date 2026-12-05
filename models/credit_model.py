from datetime import datetime, timezone

from database import credit_transactions


def record_credit(user_id, task_id, transaction_type, amount, balance_after, session):
    if task_id is None:
        event_id = f'registration:{user_id}'
    else:
        event = 'reservation' if transaction_type == 'task_posted' else 'settlement'
        event_id = f'{event}:{task_id}'
    credit_transactions.insert_one({
        '_id': event_id,
        'user_id': user_id,
        'task_id': task_id,
        'type': transaction_type,
        'amount': amount,
        'balance_after': balance_after,
        'created_at': datetime.now(timezone.utc),
    }, session=session)
