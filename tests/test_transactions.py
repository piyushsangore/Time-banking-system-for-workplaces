import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, local
from time import monotonic, sleep
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

from bson import ObjectId
from pymongo.errors import OperationFailure


TEST_URI = os.getenv('TIMEBANK_TEST_MONGO_URI')
ROOT = Path(__file__).resolve().parents[1]


class ConfigurationTests(unittest.TestCase):
    def test_required_configuration_errors(self):
        for missing in ('SECRET_KEY', 'MONGO_URI'):
            with self.subTest(setting=missing):
                env = {
                    **os.environ,
                    'PYTHON_DOTENV_DISABLED': '1',
                    'SECRET_KEY': 'test-signing-key',
                    'MONGO_URI': 'mongodb://127.0.0.1:27017',
                }
                del env[missing]
                result = subprocess.run(
                    [sys.executable, '-B', '-c', 'import config'],
                    cwd=ROOT, env=env, capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f'{missing} is required.', result.stderr)

    def test_debug_requires_explicit_configuration(self):
        for value, expected in (('', 'False'), ('1', 'True')):
            with self.subTest(value=value):
                env = {
                    **os.environ,
                    'PYTHON_DOTENV_DISABLED': '1',
                    'SECRET_KEY': 'test-signing-key',
                    'MONGO_URI': 'mongodb://127.0.0.1:27017',
                }
                env.pop('FLASK_DEBUG', None)
                if value:
                    env['FLASK_DEBUG'] = value
                result = subprocess.run(
                    [sys.executable, '-B', '-c', 'from config import Config; print(Config.DEBUG)'],
                    cwd=ROOT, env=env, capture_output=True, text=True, check=True,
                )
                self.assertEqual(result.stdout.strip(), expected)


@unittest.skipUnless(TEST_URI, 'Set TIMEBANK_TEST_MONGO_URI to a local test replica set.')
class TransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        target = urlsplit(TEST_URI)
        if (target.scheme != 'mongodb' or target.hostname not in ('127.0.0.1', 'localhost', '::1')
                or not target.port):
            raise ValueError('Use a single loopback MongoDB host and port for integration tests.')

        with patch.dict(os.environ, {
            'PYTHON_DOTENV_DISABLED': '1',
            'SECRET_KEY': 'integration-test-signing-key',
            'FLASK_DEBUG': '0',
            'MONGO_URI': TEST_URI,
            'MONGO_DB_NAME': f'timebank_test_{uuid4().hex}',
        }):
            from app import app
            from database import client, credit_transactions, db, tasks_collection, users_collection

        cls.addClassCleanup(client.close)
        if not db.name.startswith('timebank_test_'):
            raise RuntimeError('Integration tests require a generated test database.')
        cls.addClassCleanup(client.drop_database, db.name)
        cls.db_name = db.name
        cls.app = app
        cls.app.config['TESTING'] = True
        cls.tasks, cls.users = tasks_collection, users_collection
        cls.transactions = credit_transactions
        for _ in range(2):
            result = app.test_cli_runner().invoke(args=['init-credit-history'])
            if result.exit_code:
                raise RuntimeError('Could not initialize the isolated credit index.') from result.exception

    def setUp(self):
        self.transactions.delete_many({})
        self.tasks.delete_many({})
        self.users.delete_many({})
        self.creator = self.app.test_client()
        self.helper = self.app.test_client()
        self.register(self.creator, 'Creator', 'creator@example.test')
        self.register(self.helper, 'Helper', 'helper@example.test')
        self.creator_id = self.user('Creator')['_id']
        self.helper_id = self.user('Helper')['_id']

    def register(self, browser, name, email):
        response = self.protected_post(browser, '/register', {
            'name': name, 'email': email, 'password': 'integration-test-passphrase',
            'confirm_password': 'integration-test-passphrase',
        })
        self.assertEqual(response.location, '/dashboard')

    def user(self, name):
        return self.users.find_one({'name': name})

    def post_task(self, browser, credits='3', title='Review onboarding guide',
                  deadline='2099-01-01T12:00', offset='0'):
        data = {'title': title, 'description': 'Read the draft', 'duration': '2 hours', 'credits': credits}
        if deadline is not None:
            data['deadline'] = deadline
        if offset is not None:
            data['deadline_offset'] = offset
        return self.protected_post(browser, '/tasks/post', data)

    def live_task(self, title='Review onboarding guide', credits='3'):
        self.assertEqual(self.post_task(self.creator, title=title, credits=credits).location, '/dashboard')
        return self.tasks.find_one({'title': title})['_id']

    def make_overdue(self, task_id):
        self.tasks.update_one({'_id': task_id}, {'$set': {
            'deadline': datetime.now(timezone.utc) - timedelta(minutes=1),
        }})

    def form_token(self, browser):
        self.assertEqual(browser.get('/login').status_code, 200)
        with browser.session_transaction() as session:
            return session['csrf_token']

    def protected_post(self, browser, url, data=None, follow=False):
        token = self.form_token(browser)
        return browser.post(url, data={**(data or {}), 'csrf_token': token}, follow_redirects=follow)

    def cancel(self, browser, task_id, follow=False):
        return self.protected_post(browser, f'/cancel-task/{task_id}', follow=follow)

    def accept(self, browser, task_id, follow=False):
        return self.protected_post(browser, f'/accept-task/{task_id}', follow=follow)

    def incomplete(self, browser, task_id, follow=False):
        return self.protected_post(browser, f'/incomplete-task/{task_id}', follow=follow)

    def worker_environment(self):
        return {**os.environ, 'PYTHON_DOTENV_DISABLED': '1',
                'SECRET_KEY': 'integration-test-signing-key', 'MONGO_URI': TEST_URI,
                'MONGO_DB_NAME': self.db_name}

    def run_worker_once(self):
        return subprocess.run(
            [sys.executable, '-B', 'expiry_worker.py', '--once'],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
            env=self.worker_environment(),
        )

    def accepted_task(self):
        self.assertEqual(self.post_task(self.creator).location, '/dashboard')
        task_id = self.tasks.find_one({'status': 'live'}, sort=[('_id', -1)])['_id']
        self.accept(self.helper, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        return task_id

    def complete(self, browser, task_id, follow=False):
        return self.protected_post(browser, f'/complete-task/{task_id}', follow=follow)

    def as_creator(self):
        browser = self.app.test_client()
        with browser.session_transaction() as session:
            session['user_id'] = str(self.creator_id)
        return browser

    def test_valid_post_debits_credits_and_adds_task_reference(self):
        self.assertEqual(self.post_task(self.creator).location, '/dashboard')
        task = self.tasks.find_one({})
        self.assertEqual((task['status'], task['credits']), ('live', 3))
        account = self.user('Creator')
        self.assertEqual((account['credits'], account['created_tasks']), (7, [task['_id']]))

    def test_insufficient_credits(self):
        response = self.post_task(self.creator, credits='11')
        self.assertEqual(response.location, '/tasks/post')
        self.assertIn(b'not have enough credits', self.creator.get(response.location).data)
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.tasks.count_documents({}), 0)

    def test_invalid_credits(self):
        for value in ('0', '-3', '2.5', '9223372036854775808'):
            with self.subTest(credits=value):
                response = self.post_task(self.creator, credits=value)
                self.assertEqual(response.location, '/tasks/post')
                self.assertIn(b'positive whole number', self.creator.get(response.location).data)
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.tasks.count_documents({}), 0)

    def test_two_concurrent_eight_credit_posts(self):
        ready = Barrier(2)

        def post(title):
            browser = self.as_creator()
            ready.wait(timeout=10)
            return self.post_task(browser, credits='8', title=title).location

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(post, ('First', 'Second')), ['/dashboard', '/tasks/post'])
        self.assertEqual(self.tasks.count_documents({}), 1)
        self.assertEqual(self.user('Creator')['credits'], 2)
        self.assertEqual(len(self.user('Creator')['created_tasks']), 1)

    def test_task_insert_failure_rolls_back_debit_and_reference(self):
        index = self.tasks.create_index('title', unique=True)
        self.addCleanup(self.tasks.drop_index, index)
        self.assertEqual(self.post_task(self.creator).location, '/dashboard')
        before = self.user('Creator')

        response = self.post_task(self.creator)
        self.assertEqual(response.location, '/tasks/post')
        self.assertIn(b'Could not confirm the task was posted', self.creator.get(response.location).data)
        self.assertEqual(self.user('Creator'), before)
        self.assertEqual(self.tasks.count_documents({}), 1)

    def test_successful_completion_accepts_legacy_string_references(self):
        task_id = self.accepted_task()
        self.tasks.update_one({'_id': task_id}, {'$set': {
            'creator_id': str(self.creator_id), 'acceptor_id': str(self.helper_id), 'credits': '3',
        }})
        response = self.complete(self.creator, task_id, follow=True)
        self.assertIn(b'Task completed and credits transferred', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'completed')
        self.assertEqual(self.user('Helper')['credits'], 13)

    def test_repeated_completion_pays_once(self):
        task_id = self.accepted_task()
        self.complete(self.creator, task_id)
        response = self.complete(self.creator, task_id, follow=True)
        self.assertIn(b'Only accepted tasks', response.data)
        self.assertEqual(self.user('Helper')['credits'], 13)

    def test_concurrent_completion_pays_once(self):
        task_id = self.accepted_task()
        ready = Barrier(2)
        worker = local()
        original_find = self.tasks.find_one

        def find_in_transaction(*args, **kwargs):
            task = original_find(*args, **kwargs)
            if kwargs.get('session') is not None and not getattr(worker, 'read', False):
                worker.read = True
                ready.wait(timeout=10)
            return task

        def complete(_):
            return self.complete(self.as_creator(), task_id, follow=True).data

        with patch.object(self.tasks, 'find_one', side_effect=find_in_transaction):
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(complete, range(2)))

        self.assertEqual(sum(b'Task completed and credits transferred' in page for page in responses), 1)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'completed')
        self.assertEqual(self.user('Helper')['credits'], 13)

    def test_missing_recipient_rolls_back_completion(self):
        task_id = self.accepted_task()
        self.users.delete_one({'_id': self.helper_id})
        response = self.complete(self.creator, task_id, follow=True)
        self.assertIn(b'no longer exists', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')

    def test_unauthorized_completion_is_rejected(self):
        task_id = self.accepted_task()
        response = self.complete(self.helper, task_id, follow=True)
        self.assertIn(b'Only the task creator', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.assertEqual(self.user('Helper')['credits'], 10)

    def test_database_transfer_error_rolls_back_completion(self):
        task_id = self.accepted_task()
        self.users.update_one({'_id': self.helper_id}, {'$set': {'credits': 'invalid balance'}})
        response = self.complete(self.creator, task_id, follow=True)
        self.assertIn(b'Could not confirm completion', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.assertEqual(self.user('Helper')['credits'], 'invalid balance')

    def test_repeated_expiry_refunds_once_and_leaves_accepted_tasks(self):
        accepted_id = self.accepted_task()
        overdue_id = self.live_task(title='Overdue')
        self.make_overdue(accepted_id)
        self.make_overdue(overdue_id)
        self.assertEqual(self.user('Creator')['credits'], 4)

        for _ in range(2):
            result = self.run_worker_once()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.user('Creator')['credits'], 7)

        self.assertEqual(self.tasks.find_one({'_id': overdue_id})['status'], 'expired')
        self.assertEqual(self.tasks.find_one({'_id': accepted_id})['status'], 'accepted')

    def test_expiry_rolls_back_when_refund_cannot_be_applied(self):
        task_id = self.live_task()
        self.make_overdue(task_id)
        self.tasks.update_one({'_id': task_id}, {'$set': {'creator_id': ObjectId()}})
        result = self.run_worker_once()
        self.assertEqual(result.returncode, 1)
        self.assertIn('refund(s) could not be confirmed', result.stderr)
        self.assertNotIn(b'Review onboarding guide', self.helper.get('/tasks/browse').data)
        self.assertEqual(self.tasks.find_one({})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_concurrent_expiry_refunds_once(self):
        from models.task_model import TaskModel, run_transaction

        self.make_overdue(self.live_task())
        ready = Barrier(2)

        def refund(callback):
            ready.wait(timeout=10)
            return run_transaction(callback)

        def expire(_):
            return TaskModel.expire_old_tasks(datetime.now(timezone.utc))

        with patch('models.task_model.run_transaction', side_effect=refund):
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(list(pool.map(expire, range(2))), [(None, 0), (None, 0)])

        self.assertEqual(self.tasks.find_one({})['status'], 'expired')
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_cancel_does_not_remove_task_accepted_by_another_request(self):
        task_id = self.live_task()
        update = self.tasks.find_one_and_update

        def accept_then_cancel(*args, **kwargs):
            if kwargs.get('session') is not None:
                self.accept(self.helper, task_id)
            return update(*args, **kwargs)

        with patch.object(self.tasks, 'find_one_and_update', side_effect=accept_then_cancel):
            response = self.cancel(self.creator, task_id, follow=True)

        self.assertIn(b'Only the creator can cancel an eligible live task', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_existing_registration_and_login_with_real_bcrypt(self):
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertTrue(self.user('Creator')['password_hash'].startswith('$2'))
        self.protected_post(self.creator, '/logout')
        response = self.protected_post(self.creator, '/login', {
            'email': 'CREATOR@example.test', 'password': 'integration-test-passphrase',
        }, follow=True)
        self.assertIn(b'Welcome Creator', response.data)
        self.assertIn(b'Credits Available: <strong>10</strong>', response.data)

    def test_creator_can_cancel_once_and_keep_task_history(self):
        task_id = self.live_task(credits='4')
        page = self.creator.get('/tasks/mine').data
        self.assertIn(b'Cancel Task', page)
        self.assertIn(b'refund its reserved credits', page)
        self.assertIn(b'name="csrf_token"', page)

        result = self.cancel(self.creator, task_id, follow=True)
        self.assertIn(b'Task cancelled and reserved credits refunded', result.data)
        self.assertIn(b'>cancelled<', result.data)
        self.assertNotIn(b'Cancel Task', result.data)
        self.assertNotIn(b'Review onboarding guide', self.helper.get('/tasks/browse').data)
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.user('Creator')['created_tasks'], [task_id])

        again = self.cancel(self.creator, task_id, follow=True)
        self.assertIn(b'Only the creator can cancel an eligible live task', again.data)
        self.accept(self.helper, task_id)
        self.complete(self.creator, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'cancelled')
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.user('Helper')['credits'], 10)

    def test_other_user_cannot_cancel(self):
        task_id = self.live_task()
        response = self.cancel(self.helper, task_id, follow=True)
        self.assertIn(b'Only the creator can cancel an eligible live task', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_ineligible_states_cannot_cancel(self):
        task_id = self.live_task()
        for status in ('accepted', 'completed', 'expired', 'cancelled'):
            with self.subTest(status=status):
                self.tasks.update_one({'_id': task_id}, {'$set': {'status': status}})
                result = self.cancel(self.creator, task_id, follow=True)
                self.assertIn(b'Only the creator can cancel an eligible live task', result.data)
                self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], status)
                self.assertEqual(self.user('Creator')['credits'], 7)

    def test_cancellation_requires_post_and_session_csrf_token(self):
        task_id = self.live_task()
        path = f'/cancel-task/{task_id}'
        self.assertEqual(self.creator.get(path).status_code, 405)
        self.assertEqual(self.creator.get(f'/delete-task/{task_id}').status_code, 404)
        self.form_token(self.creator)
        for data in ({}, {'csrf_token': 'wrong'}, {'csrf_token': '?'},
                     {'csrf_token': self.form_token(self.helper)}):
            with self.subTest(data=data):
                self.assertEqual(self.creator.post(path, data=data).status_code, 400)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_concurrent_cancellation_refunds_once(self):
        from models.task_model import run_transaction

        task_id = self.live_task()
        ready = Barrier(2)

        def refund(callback):
            ready.wait(timeout=10)
            return run_transaction(callback)

        def cancel(_):
            return self.cancel(self.as_creator(), task_id, follow=True).data

        with patch('models.task_model.run_transaction', side_effect=refund):
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(cancel, range(2)))

        self.assertEqual(sum(b'Task cancelled and reserved credits refunded' in page for page in responses), 1)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'cancelled')
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_cancellation_races_overdue_expiry(self):
        from models.task_model import TaskModel, run_transaction

        task_id = self.live_task()
        self.make_overdue(task_id)
        ready = Barrier(2)

        def refund(callback):
            ready.wait(timeout=10)
            return run_transaction(callback)

        with patch('models.task_model.run_transaction', side_effect=refund):
            with ThreadPoolExecutor(max_workers=2) as pool:
                cancellation = pool.submit(self.cancel, self.as_creator(), task_id, True)
                expiry = pool.submit(TaskModel.expire_old_tasks, datetime.now(timezone.utc))
                self.assertEqual(cancellation.result().status_code, 200)
                self.assertEqual(expiry.result(), (None, 0))

        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'expired')
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_cancelling_overdue_live_task_applies_expiry_policy(self):
        task_id = self.live_task()
        self.make_overdue(task_id)
        response = self.cancel(self.creator, task_id, follow=True)
        self.assertIn(b'refunded on expiry', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'expired')
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_refund_database_error_rolls_back_cancellation(self):
        task_id = self.live_task()
        self.users.update_one({'_id': self.creator_id}, {'$set': {'credits': 'invalid balance'}})
        response = self.cancel(self.creator, task_id, follow=True)
        self.assertIn(b'Could not confirm cancellation', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 'invalid balance')

    def test_missing_creator_rolls_back_cancellation(self):
        from models.task_model import TaskCreditError, TaskModel

        task_id = self.live_task()
        self.users.delete_one({'_id': self.creator_id})
        with self.assertRaisesRegex(TaskCreditError, 'no longer exists'):
            TaskModel.cancel_task(task_id, self.creator_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')

    def test_posting_converts_browser_local_deadlines_to_aware_utc(self):
        for local_deadline, offset, expected in (
            ('2099-01-01T00:15', '-330', datetime(2098, 12, 31, 18, 45, tzinfo=timezone.utc)),
            ('2098-12-31T23:30', '480', datetime(2099, 1, 1, 7, 30, tzinfo=timezone.utc)),
        ):
            with self.subTest(offset=offset):
                response = self.post_task(self.creator, deadline=local_deadline, offset=offset, title=offset)
                self.assertEqual(response.location, '/dashboard')
                stored = self.tasks.find_one({'title': offset})['deadline']
                self.assertEqual(stored, expected)
                self.assertEqual(stored.utcoffset(), timedelta(0))
        self.assertIn(b'UTC', self.helper.get('/tasks/browse').data)

    def test_posting_rejects_past_equal_missing_and_malformed_deadlines(self):
        for deadline, offset in (
            (None, '0'), ('bad', '0'), ('2099-02-29T12:00', '0'),
            ('2099-01-01T12:00', None), ('2099-01-01T12:00', '841'),
            ('2000-01-01T12:00', '0'),
        ):
            with self.subTest(deadline=deadline, offset=offset):
                self.assertEqual(self.post_task(self.creator, deadline=deadline, offset=offset).location, '/tasks/post')
        with patch('models.task_model.datetime') as clock:
            clock.now.return_value = datetime(2099, 1, 1, 12, 0, tzinfo=timezone.utc)
            response = self.post_task(self.creator)
            self.assertEqual(response.location, '/tasks/post')
            self.assertIn(b'deadline in the future', self.creator.get(response.location).data)
        self.assertEqual(self.tasks.count_documents({}), 0)
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_overdue_task_cannot_be_browsed_or_accepted_with_worker_off(self):
        task_id = self.live_task()
        self.make_overdue(task_id)
        response = self.accept(self.helper, task_id, follow=True)
        self.assertIn(b'overdue or no longer available', response.data)
        self.assertNotIn(b'Review onboarding guide', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_legacy_bson_date_keeps_its_instant_and_invalid_date_is_ineligible(self):
        task_id = self.live_task()
        legacy = datetime(2099, 1, 1, 15, 0)
        self.tasks.update_one({'_id': task_id}, {'$set': {'deadline': legacy}})
        self.assertIn(b'2099-01-01 15:00 UTC', self.helper.get('/tasks/browse').data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['deadline'], legacy.replace(tzinfo=timezone.utc))

        self.tasks.update_one({'_id': task_id}, {'$unset': {'deadline': ''}})
        self.assertNotIn(b'Review onboarding guide', self.helper.get('/tasks/browse').data)
        page = self.creator.get('/tasks/mine').data
        self.assertIn(b'>Unavailable<', page)
        self.assertNotIn(b'Cancel Task', page)
        self.accept(self.helper, task_id)
        self.cancel(self.creator, task_id)
        self.assertEqual(self.run_worker_once().returncode, 0)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_overdue_accepted_task_is_labelled_and_can_still_complete(self):
        task_id = self.accepted_task()
        self.make_overdue(task_id)
        for browser in (self.creator, self.helper):
            page = browser.get('/tasks/mine').data
            self.assertIn(b'>Overdue<', page)
            self.assertIn(b'>accepted<', page)
        self.assertEqual(self.run_worker_once().returncode, 0)
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.user('Helper')['credits'], 10)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.complete(self.creator, task_id)
        self.complete(self.creator, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'completed')
        self.assertEqual(self.user('Helper')['credits'], 13)
        self.assertNotIn(b'>Overdue<', self.creator.get('/tasks/mine').data)

    def test_worker_restarts_and_handles_newly_overdue_tasks(self):
        first = self.live_task(title='First')
        second = self.live_task(title='Second')
        self.make_overdue(first)
        result = self.run_worker_once()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.make_overdue(second)
        result = self.run_worker_once()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.tasks.count_documents({'status': 'expired'}), 2)
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_worker_repeats_at_requested_interval_without_browse(self):
        first = self.live_task(title='First')
        second = self.live_task(title='Second')

        with subprocess.Popen(
            [sys.executable, '-B', 'expiry_worker.py', '--interval', '1'],
            cwd=ROOT, env=self.worker_environment(), stderr=subprocess.DEVNULL,
        ) as worker:
            try:
                for task_id in (first, second):
                    self.make_overdue(task_id)
                    until = monotonic() + 12
                    while (worker.poll() is None and monotonic() < until
                           and self.tasks.find_one({'_id': task_id})['status'] == 'live'):
                        sleep(0.1)
                    self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'expired')
                self.assertIsNone(worker.poll())
            finally:
                if worker.poll() is None:
                    worker.terminate()

        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_worker_continues_past_failed_refunds_in_bounded_batches(self):
        from models.task_model import TaskModel

        failed = self.live_task(title='Malformed creator')
        self.tasks.update_one({'_id': failed}, {'$set': {'creator_id': ObjectId()}})
        eligible = self.live_task(title='Valid creator')
        self.make_overdue(failed)
        self.make_overdue(eligible)

        now = datetime.now(timezone.utc)
        after_id, failures = TaskModel.expire_old_tasks(now, batch_size=1)
        self.assertEqual((after_id, failures), (failed, 1))
        self.assertEqual(self.user('Creator')['credits'], 4)
        after_id, failures = TaskModel.expire_old_tasks(now, after_id=after_id, batch_size=1)
        self.assertEqual((after_id, failures), (eligible, 0))
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.tasks.find_one({'_id': failed})['status'], 'live')

    def test_browse_legacy_visibility_and_no_eligible_tasks(self):
        eligible = self.live_task(title='Visible future task', credits='1')
        self.tasks.update_one({'_id': eligible}, {'$set': {'creator_id': str(self.creator_id)}})
        overdue = self.live_task(title='Overdue unavailable', credits='1')
        self.make_overdue(overdue)
        for state in ('assigned', 'accepted', 'completed', 'cancelled', 'expired', 'incomplete'):
            task_id = self.live_task(title=f'Hidden {state}', credits='1')
            changes = {'acceptor_id': self.helper_id} if state == 'assigned' else {'status': state}
            self.tasks.update_one({'_id': task_id}, {'$set': changes})

        self.assertNotIn(b'Visible future task', self.creator.get('/tasks/browse').data)
        page = self.helper.get('/tasks/browse')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Visible future task', page.data)
        self.assertIn(b'Posted by:</strong> Creator', page.data)
        self.assertNotIn(b'Overdue unavailable', page.data)
        self.assertNotIn(b'Hidden ', page.data)
        self.accept(self.helper, eligible)
        empty = self.helper.get('/tasks/browse')
        self.assertIn(b'No live tasks are available right now.', empty.data)
        self.assertIn(b'future deadlines', empty.data)
        self.assertEqual(self.tasks.find_one({'_id': overdue})['status'], 'live')

    def test_browse_database_failure_has_distinct_response(self):
        with patch('models.task_model.TaskModel.get_live_tasks', side_effect=OperationFailure('test failure')):
            response = self.helper.get('/tasks/browse')
        self.assertEqual(response.status_code, 503)
        self.assertIn(b'Browse Tasks is temporarily unavailable', response.data)
        self.assertNotIn(b'No live tasks', response.data)

    def test_post_only_and_csrf_for_all_mutations(self):
        task_id = self.live_task()
        for url in (f'/accept-task/{task_id}', f'/complete-task/{task_id}', f'/cancel-task/{task_id}',
                    f'/incomplete-task/{task_id}', '/logout'):
            self.assertEqual(self.creator.get(url).status_code, 405)
        token = self.form_token(self.helper)
        self.form_token(self.creator)
        for url in ('/login', '/register', '/tasks/post', f'/accept-task/{task_id}',
                    f'/complete-task/{task_id}', f'/cancel-task/{task_id}', f'/incomplete-task/{task_id}', '/logout'):
            for data in ({}, {'csrf_token': 'wrong'}, {'csrf_token': token}):
                with self.subTest(url=url):
                    self.assertEqual(self.creator.post(url, data=data).status_code, 400)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.transactions.count_documents({}), 3)
        self.assertEqual(self.creator.get('/dashboard').status_code, 200)

    def test_invalid_stale_and_anonymous_sessions_cannot_mutate(self):
        task_id = self.live_task()
        for user_id in (None, 'invalid', str(ObjectId())):
            browser = self.app.test_client()
            if user_id:
                with browser.session_transaction() as session:
                    session['user_id'] = user_id
            for url in (f'/accept-task/{task_id}', f'/complete-task/{task_id}', f'/cancel-task/{task_id}',
                        f'/incomplete-task/{task_id}', '/tasks/post', '/logout'):
                self.assertEqual(self.protected_post(browser, url).location, '/login')
            self.assertEqual(browser.get('/credits/history').location, '/login')
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_acceptance_rejects_self_assigned_and_invalid_ids(self):
        task_id = self.live_task()
        for creator_ref in (self.creator_id, str(self.creator_id), str(self.creator_id).upper()):
            self.tasks.update_one({'_id': task_id}, {'$set': {'creator_id': creator_ref}})
            self.assertNotIn(b'Review onboarding guide', self.creator.get('/tasks/browse').data)
            self.accept(self.creator, task_id)
            self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.tasks.update_one({'_id': task_id}, {'$set': {'acceptor_id': ObjectId()}})
        self.accept(self.helper, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertIn(b'Invalid task ID', self.accept(self.helper, 'invalid', follow=True).data)

    def test_two_helpers_cannot_both_accept(self):
        task_id = self.live_task()
        second = self.app.test_client()
        self.register(second, 'Second', 'second@example.test')
        ready = Barrier(2)

        def accept(browser):
            ready.wait(timeout=10)
            return self.accept(browser, task_id, follow=True).data

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(accept, (self.helper, second)))
        self.assertEqual(sum(b'Task accepted successfully' in page for page in responses), 1)
        self.assertEqual(self.transactions.count_documents({'task_id': task_id}), 1)

    def test_incomplete_requires_owner_accepted_status_and_deadline(self):
        task_id = self.accepted_task()
        self.assertNotIn(b'Mark as Incomplete', self.creator.get('/tasks/mine').data)
        self.incomplete(self.creator, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')

        from models.task_model import tasks_collection
        tasks_collection.update_one({'_id': task_id}, [{'$set': {'deadline': '$$NOW'}}])
        self.assertIn(b'Mark as Incomplete', self.creator.get('/tasks/mine').data)
        self.assertNotIn(b'Mark as Incomplete', self.helper.get('/tasks/mine').data)
        other = self.app.test_client()
        self.register(other, 'Other', 'other@example.test')
        for browser in (self.helper, other):
            self.incomplete(browser, task_id)
            self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.tasks.update_one({'_id': task_id}, {'$unset': {'deadline': ''}})
        self.incomplete(self.creator, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.make_overdue(task_id)
        for state in ('live', 'completed', 'cancelled', 'expired', 'incomplete'):
            self.tasks.update_one({'_id': task_id}, {'$set': {'status': state}})
            self.incomplete(self.creator, task_id)
            self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], state)
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.transactions.count_documents({'task_id': task_id}), 1)

    def test_incomplete_refunds_exact_offer_and_preserves_both_histories(self):
        task_id = self.live_task(credits='4')
        self.accept(self.helper, task_id)
        self.tasks.update_one({'_id': task_id}, [{'$set': {'deadline': '$$NOW'}}])
        result = self.incomplete(self.creator, task_id, follow=True)
        self.assertIn(b'No helper reward was paid', result.data)
        self.assertIn(b'>incomplete<', self.helper.get('/tasks/mine').data)
        self.assertIn(b'>incomplete<', self.creator.get('/tasks/mine').data)
        self.complete(self.creator, task_id)
        self.incomplete(self.creator, task_id)
        self.cancel(self.creator, task_id)
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.user('Helper')['credits'], 10)
        entry = self.transactions.find_one({'_id': f'settlement:{task_id}'})
        self.assertEqual((entry['type'], entry['user_id'], entry['task_id'], entry['amount'], entry['balance_after']),
                         ('task_incomplete', self.creator_id, task_id, 4, 10))

    def test_incomplete_concurrent_repeat_or_complete_has_one_settlement(self):
        from models.task_model import run_transaction

        for other in (self.incomplete, self.complete):
            with self.subTest(other=other.__name__):
                task_id = self.accepted_task()
                self.make_overdue(task_id)
                before = (self.user('Creator')['credits'], self.user('Helper')['credits'])
                ready = Barrier(2)

                def synchronized(callback):
                    ready.wait(timeout=10)
                    return run_transaction(callback)

                def submit(action):
                    return action(self.as_creator(), task_id)

                with patch('models.task_model.run_transaction', side_effect=synchronized):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        list(pool.map(submit, (self.incomplete, other)))
                after = (self.user('Creator')['credits'], self.user('Helper')['credits'])
                self.assertIn(after, [(before[0]+3, before[1]), (before[0], before[1]+3)])
                self.assertEqual(self.transactions.count_documents({'_id': f'settlement:{task_id}'}), 1)
                state = self.tasks.find_one({'_id': task_id})['status']
                self.assertEqual(state, 'incomplete' if after[0] > before[0] else 'completed')
                if other == self.incomplete:
                    self.assertEqual(state, 'incomplete')

    def test_failed_incomplete_refund_or_ledger_insert_rolls_back(self):
        task_id = self.accepted_task()
        self.make_overdue(task_id)
        self.users.update_one({'_id': self.creator_id}, {'$set': {'credits': 'invalid'}})
        self.incomplete(self.creator, task_id)
        self.assertEqual(self.transactions.count_documents({'task_id': task_id}), 1)
        self.users.update_one({'_id': self.creator_id}, {'$set': {'credits': 7}})
        self.transactions.insert_one({'_id': f'settlement:{task_id}'})
        response = self.incomplete(self.creator, task_id, follow=True)
        self.assertIn(b'Could not confirm the refund', response.data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.user('Helper')['credits'], 10)

    def test_ledger_records_bonus_debit_payout_cancellation_and_expiry(self):
        bonus = self.transactions.find_one({'_id': f'registration:{self.creator_id}'})
        self.assertEqual((bonus['type'], bonus['amount'], bonus['balance_after'], bonus['task_id']),
                         ('registration_bonus', 10, 10, None))
        completed = self.accepted_task()
        self.assertEqual(self.transactions.count_documents({'task_id': completed}), 1)
        debit = self.transactions.find_one({'_id': f'reservation:{completed}'})
        self.assertEqual((debit['user_id'], debit['type'], debit['amount'], debit['balance_after']),
                         (self.creator_id, 'task_posted', -3, 7))
        self.complete(self.creator, completed)
        self.complete(self.creator, completed)
        cancelled = self.live_task(title='Cancelled')
        self.cancel(self.creator, cancelled)
        expired = self.live_task(title='Expired')
        self.make_overdue(expired)
        self.assertEqual(self.run_worker_once().returncode, 0)
        for task_id, kind, user_id, balance in (
            (completed, 'task_completed', self.helper_id, 13),
            (cancelled, 'task_cancelled', self.creator_id, 7),
            (expired, 'task_expired', self.creator_id, 7),
        ):
            entry = self.transactions.find_one({'_id': f'settlement:{task_id}'})
            self.assertEqual((entry['type'], entry['user_id'], entry['task_id'], entry['amount'], entry['balance_after']),
                             (kind, user_id, task_id, 3, balance))
            self.assertEqual(entry['created_at'].utcoffset(), timedelta(0))
        self.assertEqual(self.user('Creator')['credits'] + self.user('Helper')['credits'], 20)

    def test_registration_and_posting_abort_if_ledger_write_fails(self):
        browser = self.app.test_client()
        from models.credit_model import credit_transactions

        with patch.object(credit_transactions, 'insert_one', side_effect=OperationFailure('test ledger failure')):
            result = self.protected_post(browser, '/register', {
                'name': 'Failed', 'email': 'failed@example.test',
                'password': 'test-password', 'confirm_password': 'test-password',
            })
            self.assertEqual(result.location, '/register')
            self.assertEqual(self.post_task(self.creator).location, '/tasks/post')
        self.assertEqual(browser.get('/dashboard').location, '/login')
        self.assertIsNone(self.user('Failed'))
        self.assertEqual(self.tasks.count_documents({}), 0)
        self.assertEqual(self.user('Creator')['credits'], 10)
        self.assertEqual(self.transactions.count_documents({}), 2)

    def test_retried_post_has_one_debit_and_a_stable_event_id(self):
        from models.credit_model import credit_transactions

        insert = credit_transactions.insert_one
        events = []

        def insert_then_retry(doc, **kwargs):
            result = insert(doc, **kwargs)
            events.append(doc['_id'])
            if len(events) == 1:
                raise OperationFailure('test retry', details={'errorLabels': ['TransientTransactionError']})
            return result

        with patch.object(credit_transactions, 'insert_one', side_effect=insert_then_retry):
            task_id = self.live_task()
        self.assertEqual(events, [f'reservation:{task_id}']*2)
        self.assertEqual(self.tasks.count_documents({}), 1)
        self.assertEqual(self.transactions.count_documents({'task_id': task_id}), 1)
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_history_scopes_filters_task_titles_and_paginates(self):
        task_id = self.live_task(title='Creator-only title')
        self.cancel(self.creator, task_id)
        self.assertIn(b'Creator-only title', self.creator.get('/credits/history?filter=refunded').data)
        self.assertIn(b'Task posted', self.creator.get('/credits/history?filter=spent').data)
        self.assertIn(b'Registration bonus', self.creator.get('/credits/history?filter=earned').data)
        self.assertNotIn(b'Creator-only title', self.helper.get(f'/credits/history?user_id={self.creator_id}').data)
        self.assertEqual(self.helper.get(f'/credits/history?before=reservation:{task_id}').status_code, 400)
        self.assertIn(b'No recorded transactions', self.helper.get('/credits/history?filter=spent').data)

        start = datetime.now(timezone.utc) + timedelta(minutes=1)
        for i in range(21):
            self.transactions.insert_one({
                '_id': f'test-page-{i:02}', 'created_at': start, 'user_id': self.creator_id,
                'task_id': None, 'type': 'task_posted', 'amount': -1, 'balance_after': 500+i,
            })
        first = self.creator.get('/credits/history?filter=spent').data
        self.assertNotIn(b'<td>500</td>', first)
        self.assertIn(b'<td>520</td>', first)
        next_page = re.search(rb'href="([^"]*before=[^"]*)">Older transactions', first).group(1)
        older = self.creator.get(next_page.decode().replace('&amp;', '&')).data
        self.assertIn(b'<td>500</td>', older)
        self.assertNotIn(b'<td>520</td>', older)
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_login_and_logout_rotate_form_token(self):
        old_token = self.form_token(self.creator)
        self.assertEqual(self.protected_post(self.creator, '/logout').location, '/login')
        self.assertNotEqual(self.form_token(self.creator), old_token)
        before_login = self.form_token(self.creator)
        response = self.protected_post(self.creator, '/login', {
            'email': 'creator@example.test', 'password': 'integration-test-passphrase',
        })
        self.assertEqual(response.location, '/dashboard')
        self.assertNotEqual(self.form_token(self.creator), before_login)

    def test_head_on_form_routes_is_read_only(self):
        for url in ('/register', '/login', '/tasks/post', '/post-task'):
            with self.subTest(url=url):
                response = self.creator.head(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b'')
        self.assertEqual(self.users.count_documents({}), 2)
        self.assertEqual(self.tasks.count_documents({}), 0)
        self.assertEqual(self.transactions.count_documents({}), 2)
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_existing_user_balance_has_no_fabricated_history(self):
        legacy = self.user('Creator')
        legacy.update(_id=ObjectId(), name='Legacy', email='legacy@example.test', credits=37)
        self.users.insert_one(legacy)
        browser = self.app.test_client()
        response = self.protected_post(browser, '/login', {
            'email': legacy['email'], 'password': 'integration-test-passphrase',
        })
        self.assertEqual(response.location, '/dashboard')
        self.assertEqual(self.app.test_cli_runner().invoke(args=['init-credit-history']).exit_code, 0)
        page = browser.get('/credits/history').data
        self.assertIn(b'Credits Available: <strong>37</strong>', page)
        self.assertIn(b'No recorded transactions', page)
        self.assertEqual(self.transactions.count_documents({'user_id': legacy['_id']}), 0)
        self.assertEqual(self.user('Legacy')['credits'], 37)
