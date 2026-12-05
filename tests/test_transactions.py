import os
from pathlib import Path
import re
from html import unescape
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
            from database import auth_sessions, client, credit_transactions, db, keywords_collection, live_tasks_cache, tasks_collection, users_collection
            from models.task_discovery import initialize_discovery

        cls.addClassCleanup(client.close)
        if not db.name.startswith('timebank_test_'):
            raise RuntimeError('Integration tests require a generated test database.')
        cls.addClassCleanup(client.drop_database, db.name)
        cls.db_name = db.name
        cls.app = app
        cls.app.config['TESTING'] = True
        cls.tasks, cls.users = tasks_collection, users_collection
        cls.transactions = credit_transactions
        cls.sessions = auth_sessions
        cls.cache, cls.keywords = live_tasks_cache, keywords_collection
        initialize_discovery()
        for _ in range(2):
            result = app.test_cli_runner().invoke(args=['init-credit-history'])
            if result.exit_code:
                raise RuntimeError('Could not initialize the isolated credit index.') from result.exception
        result = app.test_cli_runner().invoke(args=['init-performance'])
        if result.exit_code:
            raise RuntimeError('Could not initialize the isolated task and session indexes.') from result.exception

    def setUp(self):
        self.sessions.delete_many({})
        self.cache.delete_many({})
        self.keywords.delete_many({})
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
                  deadline='2099-01-01T12:00', offset='0', keywords=(), duration='120', description='Read the draft'):
        data = {'title': title, 'description': description, 'credits': credits}
        if duration is not None:
            data['duration'] = duration
        if deadline is not None:
            data['deadline'] = deadline
        if offset is not None:
            data['deadline_offset'] = offset
        data['keywords'] = list(keywords)
        return self.protected_post(browser, '/tasks/post', data)

    def live_task(self, title='Review onboarding guide', credits='3'):
        self.assertEqual(self.post_task(self.creator, title=title, credits=credits).location, '/dashboard')
        return self.tasks.find_one({'title': title})['_id']

    def make_overdue(self, task_id):
        deadline = {'$set': {'deadline': datetime.now(timezone.utc) - timedelta(minutes=1)}}
        self.tasks.update_one({'_id': task_id}, deadline)
        self.cache.update_one({'_id': task_id}, deadline)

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
        response = self.protected_post(browser, '/login', {
            'email': 'creator@example.test', 'password': 'integration-test-passphrase',
        })
        self.assertEqual(response.location, '/dashboard')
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
            if isinstance(args[1], list):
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
        self.assertIn(b'class="balance-value">10<', response.data)

    def test_guide_and_shared_navigation(self):
        guest = self.app.test_client().get('/guide')
        self.assertEqual(guest.status_code, 200)
        self.assertIn(b'10 starting credits', guest.data)
        self.assertIn(b'up to five keywords', guest.data)
        self.assertNotIn(b'action="/logout"', guest.data)
        guide = self.creator.get('/guide')
        self.assertIn(b'href="/guide" aria-current="page"', guide.data)
        self.assertIn(b'method="post" action="/logout"', guide.data)
        self.assertIn(b'name="csrf_token"', guide.data)
        self.assertIn(b'href="/credits/history"', guide.data)
        error = self.creator.get('/tasks/browse?sort=unknown')
        self.assertEqual(error.status_code, 400)
        self.assertIn(b'<h1>Bad Request</h1>', error.data)
        self.assertIn(b'Invalid task sort or matching option.', error.data)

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
        from models.task_discovery import reconcile_cache

        task_id = self.live_task()
        legacy = datetime(2099, 1, 1, 15, 0)
        self.tasks.update_one({'_id': task_id}, {'$set': {'deadline': legacy}})
        reconcile_cache()
        self.assertIn(b'2099-01-01 15:00 UTC', self.helper.get('/tasks/browse').data)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['deadline'], legacy.replace(tzinfo=timezone.utc))

        self.tasks.update_one({'_id': task_id}, {'$unset': {'deadline': ''}})
        reconcile_cache()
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
        for browser, category in ((self.creator, 'created'), (self.helper, 'accepted')):
            page = browser.get('/tasks/mine?category=' + category).data
            self.assertIn(b'data-status="overdue">Overdue<', page)
            self.assertIn(b'>accepted<', page)
        self.assertEqual(self.run_worker_once().returncode, 0)
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.user('Helper')['credits'], 10)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'accepted')
        self.complete(self.creator, task_id)
        self.complete(self.creator, task_id)
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'completed')
        self.assertEqual(self.user('Helper')['credits'], 13)
        self.assertNotIn(b'data-status="overdue">Overdue<', self.creator.get('/tasks/mine').data)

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
        after, failures = TaskModel.expire_old_tasks(now, batch_size=1)
        self.assertEqual((after[1], failures), (failed, 1))
        self.assertEqual(self.user('Creator')['credits'], 4)
        after, failures = TaskModel.expire_old_tasks(now, after=after, batch_size=1)
        self.assertEqual((after[1], failures), (eligible, 0))
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.tasks.find_one({'_id': failed})['status'], 'live')

    def test_browse_legacy_visibility_and_no_eligible_tasks(self):
        from models.task_discovery import reconcile_cache

        eligible = self.live_task(title='Visible future task', credits='1')
        self.tasks.update_one({'_id': eligible}, {'$set': {'creator_id': str(self.creator_id)}})
        overdue = self.live_task(title='Overdue unavailable', credits='1')
        self.make_overdue(overdue)
        for state in ('assigned', 'accepted', 'completed', 'cancelled', 'expired', 'incomplete'):
            task_id = self.live_task(title=f'Hidden {state}', credits='1')
            changes = {'acceptor_id': self.helper_id} if state == 'assigned' else {'status': state}
            self.tasks.update_one({'_id': task_id}, {'$set': changes})
        reconcile_cache()

        self.assertNotIn(b'Visible future task', self.creator.get('/tasks/browse').data)
        page = self.helper.get('/tasks/browse')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Visible future task', page.data)
        self.assertIn(b'<dt>Posted by</dt><dd>Creator</dd>', page.data)
        self.assertNotIn(b'Overdue unavailable', page.data)
        self.assertNotIn(b'Hidden ', page.data)
        self.accept(self.helper, eligible)
        empty = self.helper.get('/tasks/browse')
        self.assertIn(b'No live tasks are available right now.', empty.data)
        self.assertIn(b'future deadlines', empty.data)
        self.assertEqual(self.tasks.find_one({'_id': overdue})['status'], 'live')

    def test_browse_database_failure_has_distinct_response(self):
        with patch('models.task_model.TaskModel.live_query', side_effect=OperationFailure('test failure')):
            with self.assertLogs(self.app.logger, level='WARNING') as logs:
                response = self.helper.get('/tasks/browse')
        self.assertIn('type=OperationFailure', logs.output[0])
        self.assertIn('request_id=', logs.output[0])
        self.assertNotIn('test failure', logs.output[0])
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
        self.assertNotIn(b'Mark as Incomplete', self.helper.get('/tasks/mine?category=accepted').data)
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
        self.assertIn(b'>incomplete<', self.helper.get('/tasks/mine?category=accepted').data)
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
        self.assertNotIn(b'</span>500</td>', first)
        self.assertIn(b'</span>520</td>', first)
        next_page = re.search(rb'href="([^"]*page=2[^"]*)" rel="next"', first).group(1)
        middle = self.creator.get(unescape(next_page.decode())).data
        self.assertIn(b'Showing 11', middle)
        older = self.creator.get('/credits/history?filter=spent&page=3').data
        self.assertIn(b'</span>500</td>', older)
        self.assertNotIn(b'</span>520</td>', older)
        legacy = self.creator.get('/credits/history?filter=spent&before=test-page-10').data
        self.assertIn(b'</span>500</td>', legacy)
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

    def test_session_revocation_rejects_previous_cookie_and_keeps_other_devices(self):
        second_device = self.as_creator()
        cookie_name = self.app.config['SESSION_COOKIE_NAME']
        csrf = self.form_token(self.creator)
        previous = self.creator.get_cookie(cookie_name)
        self.assertEqual(self.protected_post(self.creator, '/logout').location, '/login')
        self.assertEqual(self.creator.get('/dashboard').location, '/login')
        self.assertEqual(second_device.get('/dashboard').status_code, 200)
        fresh_browser = self.app.test_client()
        fresh_browser.set_cookie(cookie_name, previous.value)
        self.assertEqual(fresh_browser.post('/tasks/post', data={'csrf_token': csrf}).location, '/login')
        fresh_browser.set_cookie(cookie_name, previous.value)
        response = fresh_browser.get('/tasks/keywords', headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.tasks.count_documents({}), 0)

    def test_failed_revocation_does_not_report_success(self):
        with patch.object(self.sessions, 'delete_one', side_effect=OperationFailure('fixture failure')):
            with self.assertLogs(self.app.logger, level='WARNING'):
                response = self.protected_post(self.creator, '/logout')
        self.assertEqual(response.status_code, 503)
        self.assertIn(b'Could not confirm sign-out', response.data)
        self.assertNotIn(b'You have been logged out', response.data)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.creator.get('/dashboard').status_code, 200)

    def test_expired_and_deleted_account_sessions_are_rejected(self):
        from security import session_key

        with self.creator.session_transaction() as session:
            key = session_key(session['auth_token'])
        self.sessions.update_one({'_id': key}, {'$set': {'expires_at': datetime.now(timezone.utc) - timedelta(seconds=1)}})
        self.assertEqual(self.creator.get('/dashboard').location, '/login')
        self.users.delete_one({'_id': self.helper_id})
        self.assertEqual(self.helper.get('/dashboard').location, '/login')

    def test_private_cache_headers_toasts_and_favicon(self):
        for path in ('/login', '/register', '/dashboard', '/tasks/browse', '/tasks/mine', '/credits/history', '/tasks/keywords'):
            self.assertEqual(self.creator.get(path).headers['Cache-Control'], 'no-store', path)
        for path in ('/static/app.css', '/static/timebank.svg', '/favicon.ico'):
            with self.creator.get(path) as first:
                self.assertEqual(first.status_code, 200)
                self.assertNotIn('no-store', first.headers['Cache-Control'])
                with self.creator.get(path, headers={'If-None-Match': first.headers['ETag']}) as cached:
                    self.assertEqual(cached.status_code, 304)
        with self.creator.get('/favicon.ico') as icon:
            self.assertEqual(icon.mimetype, 'image/svg+xml')
        result = self.protected_post(self.creator, '/logout', follow=True)
        self.assertEqual(result.headers['Cache-Control'], 'no-store')
        self.assertIn(b'class="toast show flash-toast" data-category="info"', result.data)
        self.assertIn(b'You have been logged out.', result.data)
        self.assertIn('HttpOnly', result.headers['Set-Cookie'])
        self.assertIn('SameSite=Lax', result.headers['Set-Cookie'])

    def test_shared_page_sizes_caps_and_last_page(self):
        from models.task_discovery import reconcile_cache
        from pagination import Pagination

        now = datetime.now(timezone.utc)
        for index in range(55):
            task = {
                'creator_id': self.creator_id, 'title': f'Page example {index}', 'description': 'Notes',
                'deadline': now + timedelta(days=1), 'created_at': now, 'status': 'live', 'acceptor_id': None,
                'credits': 1, 'duration': index + 1, 'keywords': [],
            }
            self.tasks.insert_one(task)
            self.transactions.insert_one({
                '_id': f'demo-{index}', 'user_id': self.creator_id, 'task_id': task['_id'],
                'type': 'task_posted', 'created_at': now, 'amount': -1, 'balance_after': 9,
            })
        reconcile_cache()
        for browser, path in (
            (self.helper, '/tasks/browse'), (self.creator, '/tasks/mine'), (self.creator, '/credits/history?filter=spent'),
        ):
            pattern = '&' if '?' in path else '?'
            with self.subTest(path=path):
                default = browser.get(path)
                self.assertEqual(default.status_code, 200)
                self.assertIn('Showing 1–10 of 55 results'.encode(), default.data)
                self.assertIn(b'aria-current="true"\n           aria-label="10 records per page"', default.data)
                self.assertIn(b'aria-label="20 records per page"', default.data)
                self.assertNotIn(b'aria-label="5 records per page"', default.data)
                for args, expected in (
                    ('per_page=20&page=2', '21–40 of 55'), ('per_page=10&page=1', '1–10 of 55'),
                    ('per_page=10&page=99999999', '51–55 of 55'), ('per_page=all&page=1', '1–50 of 55'),
                ):
                    page = browser.get(path + pattern + args)
                    self.assertEqual(page.status_code, 200)
                    self.assertIn(expected.encode(), page.data)
                    if 'all' in args:
                        self.assertIn(b'All shows up to 50 results. Choose 10 or 20', page.data)
                for args in ('per_page=5', 'per_page=500', 'page=0', 'page=-1', 'page=text'):
                    self.assertEqual(browser.get(path + pattern + args).status_code, 400)
        capped = Pagination((1_000_000, '20'), 9000)
        self.assertEqual((capped.shown, capped.offset), (5000, 4980))

    def test_my_tasks_tab_status_historical_keywords_and_ownership(self):
        overdue = self.live_task(title='Past editing')
        completed = self.post_task(self.creator, title='Historical wording', keywords=['Copy editing'])
        self.assertEqual(completed.location, '/dashboard')
        editing_id = self.tasks.find_one({'title': 'Historical wording'})['_id']
        self.accept(self.helper, editing_id)
        self.complete(self.creator, editing_id)
        self.accept(self.helper, overdue)
        self.make_overdue(overdue)
        active = self.live_task(title='Current review')
        self.accept(self.helper, active)
        self.assertNotIn(b'Past editing', self.helper.get('/tasks/mine').data)
        self.assertNotIn(b'Past editing', self.helper.get('/tasks/mine?category=accepted&status=accepted').data)
        overdue_page = self.helper.get('/tasks/mine?category=accepted&status=overdue')
        self.assertIn(b'Past editing', overdue_page.data)
        self.assertNotIn(b'Current review', overdue_page.data)
        rows = self.helper.get('/tasks/mine?category=accepted&status=completed&keywords=copy+editing')
        self.assertIn(b'Historical wording', rows.data)
        self.assertNotIn(b'Current review', rows.data)
        self.assertEqual(self.helper.get('/tasks/mine?category=accepted&status=cancelled').status_code, 400)
        modified = self.helper.get(f'/tasks/mine?category=created&user_id={self.creator_id}')
        self.assertNotIn(b'Historical wording', modified.data)
        self.assertEqual(self.helper.get('/tasks/keywords?q=copy').json['options'][0]['display_name'], 'Copy editing')
        self.assertEqual(self.helper.get('/tasks/keywords?q=copy&live=1').json['options'], [])

    def test_acceptance_preserves_filters_and_clamps_empty_last_page(self):
        self.users.update_one({'_id': self.creator_id}, {'$inc': {'credits': 1}})
        for index in range(11):
            response = self.post_task(self.creator, title=f'Fixture {index}', credits=1, keywords=['Editing'])
            self.assertEqual(response.location, '/dashboard')
        path = '/tasks/browse?per_page=10&keywords=editing&match=all&sort=oldest&page=2'
        page = self.helper.get(path)
        self.assertIn('Showing 11–11 of 11'.encode(), page.data)
        task = self.tasks.find_one({'title': 'Fixture 10'})
        response = self.protected_post(self.helper, f"/accept-task/{task['_id']}", {
            'return_query': path.split('?')[1],
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Showing 1–10 of 10'.encode(), response.data)
        self.assertIn(b'Editing', response.data)
        self.assertIn(b'Task accepted successfully.', response.data)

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
        self.assertIn(b'Available credits</span><strong>37</strong>', page)
        self.assertIn(b'No recorded transactions', page)
        self.assertEqual(self.transactions.count_documents({'user_id': legacy['_id']}), 0)
        self.assertEqual(self.user('Legacy')['credits'], 37)

    def test_cache_contains_only_projected_live_tasks(self):
        self.assertEqual(self.post_task(self.creator, keywords=['Coding', 'Design']).location, '/dashboard')
        task = self.tasks.find_one({})
        cached = self.cache.find_one({'_id': task['_id']})
        self.assertEqual(self.cache.count_documents({}), 1)
        self.assertEqual(cached, {key: value for key, value in task.items() if key not in ('status', 'acceptor_id')})
        self.accept(self.helper, task['_id'])
        self.assertIsNone(self.cache.find_one({'_id': task['_id']}))
        self.complete(self.creator, task['_id'])
        self.assertIsNone(self.cache.find_one({'_id': task['_id']}))

    def test_post_cache_keyword_and_ledger_failures_roll_back_every_write(self):
        for collection, method in (
            (self.cache, 'insert_one'), (self.keywords, 'update_one'), (self.transactions, 'insert_one'),
        ):
            with self.subTest(method=method):
                with patch.object(collection, method, side_effect=OperationFailure('test write failure')):
                    self.assertEqual(self.post_task(self.creator, keywords=['Coding']).location, '/tasks/post')
                self.assertEqual(self.user('Creator')['credits'], 10)
                self.assertEqual(self.user('Creator')['created_tasks'], [])
                self.assertEqual(self.tasks.count_documents({}), 0)
                self.assertEqual(self.cache.count_documents({}), 0)
                self.assertEqual(self.keywords.count_documents({}), 0)
                self.assertEqual(self.transactions.count_documents({}), 2)

    def test_cache_removal_failure_rolls_back_acceptance_cancellation_and_expiry(self):
        from models.task_model import TaskModel

        task_id = self.live_task()
        for action, actor in ((self.accept, self.helper), (self.cancel, self.creator)):
            with patch.object(self.cache, 'delete_one', side_effect=OperationFailure('test removal failure')):
                action(actor, task_id)
            self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
            self.assertEqual(self.user('Creator')['credits'], 7)
        self.make_overdue(task_id)
        with patch.object(self.cache, 'delete_one', side_effect=OperationFailure('test removal failure')):
            self.assertEqual(TaskModel.expire_old_tasks(datetime.now(timezone.utc)), (None, 1))
        self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'live')
        self.assertEqual(self.transactions.count_documents({'task_id': task_id}), 1)
        self.assertIsNotNone(self.cache.find_one({'_id': task_id}))
        self.assertEqual(TaskModel.expire_old_tasks(datetime.now(timezone.utc)), (None, 0))
        self.assertIsNone(self.cache.find_one({'_id': task_id}))
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_cancel_and_incomplete_leave_no_cache_entry(self):
        cancelled = self.live_task(title='Cancelled')
        self.cancel(self.creator, cancelled)
        self.cancel(self.creator, cancelled)
        self.assertIsNone(self.cache.find_one({'_id': cancelled}))
        self.assertEqual(self.user('Creator')['credits'], 10)
        task_id = self.accepted_task()
        self.make_overdue(task_id)
        self.incomplete(self.creator, task_id)
        self.assertIsNone(self.cache.find_one({'_id': task_id}))
        self.assertEqual(self.user('Creator')['credits'], 10)

    def test_reconciliation_backfills_legacy_and_overdue_tasks_without_financial_writes(self):
        from models.task_discovery import initialize_discovery

        self.assertEqual(self.post_task(self.creator, keywords=['Coding']).location, '/dashboard')
        live = self.tasks.find_one({})
        overdue = self.live_task(title='Legacy overdue')
        self.make_overdue(overdue)
        self.tasks.update_one({'_id': overdue}, {'$unset': {'keywords': ''}})
        self.cache.delete_many({})
        self.cache.insert_one({'_id': ObjectId()})
        before = (list(self.tasks.find()), list(self.users.find()), list(self.transactions.find()))
        self.assertEqual(initialize_discovery(), (2, 1))
        self.assertEqual(initialize_discovery(), (2, 0))
        self.assertEqual(self.cache.find_one({'_id': live['_id']})['keywords'], ['coding'])
        self.assertEqual(self.cache.find_one({'_id': overdue})['keywords'], [])
        self.assertEqual(self.keywords.find_one({'_id': 'coding'})['usage_count'], 1)
        self.assertEqual(self.keywords.find_one({'_id': 'design'})['usage_count'], 0)
        self.assertEqual((list(self.tasks.find()), list(self.users.find()), list(self.transactions.find())), before)

    def test_expiry_repairs_stale_cache_without_refunding_non_overdue_sources(self):
        from models.task_model import TaskModel

        live = self.live_task(title='Live')
        accepted = self.live_task(title='Accepted')
        self.accept(self.helper, accepted)
        past = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.cache.update_one({'_id': live}, {'$set': {'deadline': past}})
        self.cache.insert_many([{'_id': accepted, 'deadline': past}, {'_id': ObjectId(), 'deadline': past}])
        self.assertEqual(TaskModel.expire_old_tasks(datetime.now(timezone.utc)), (None, 0))
        self.assertEqual(self.cache.count_documents({}), 1)
        self.assertEqual(self.cache.find_one({'_id': live})['deadline'], self.tasks.find_one({'_id': live})['deadline'])
        self.assertEqual(self.tasks.find_one({'_id': accepted})['status'], 'accepted')
        self.assertEqual(self.user('Creator')['credits'], 4)
        self.assertEqual(self.transactions.count_documents({'type': 'task_expired'}), 0)

    def test_keyword_limits_validation_and_normalization(self):
        for keywords in (['One', 'Two', 'Three', 'Four', 'Five', 'Six'],
                         ['Coding', ' CODING '], ['  '], ['x' * 41], ['<script>']):
            with self.subTest(keywords=keywords):
                self.assertEqual(self.post_task(self.creator, keywords=keywords).location, '/tasks/post')
                self.assertEqual(self.tasks.count_documents({}), 0)
                self.assertEqual(self.keywords.count_documents({}), 0)
                self.assertEqual(self.user('Creator')['credits'], 10)
        chosen = ['  Data  Analysis  ', 'CODING', 'C++', 'Testing', 'Review']
        self.assertEqual(self.post_task(self.creator, keywords=chosen).location, '/dashboard')
        task = self.tasks.find_one({})
        self.assertEqual(task['keywords'], ['data analysis', 'coding', 'c++', 'testing', 'review'])
        self.assertEqual(self.cache.find_one({'_id': task['_id']})['keywords'], task['keywords'])
        self.assertEqual(self.keywords.count_documents({'usage_count': 1}), 5)
        self.cancel(self.creator, task['_id'])
        self.assertEqual(self.keywords.count_documents({'usage_count': 1}), 5)

    def test_keyword_options_search_popularity_and_read_only_other(self):
        from models.task_discovery import initialize_discovery

        initialize_discovery()
        found = self.creator.get('/tasks/keywords?exact=+CODING+').json
        self.assertEqual(found, {'_id': 'coding', 'display_name': 'Coding'})
        self.assertEqual(self.creator.get('/tasks/keywords?exact=Data+Review').json['_id'], 'data review')
        self.assertIsNone(self.keywords.find_one({'_id': 'data review'}))
        self.post_task(self.creator, credits='1', keywords=['Data Review', found['_id']])
        self.post_task(self.creator, credits='1', keywords=['DATA REVIEW', 'Data Brief'])
        ranked = self.helper.get('/tasks/keywords?q=data').json['options']
        self.assertEqual([option['_id'] for option in ranked], ['data review', 'data brief', 'data analysis'])
        self.assertEqual(self.keywords.find_one({'_id': 'coding'})['display_name'], 'Coding')
        first = self.helper.get('/tasks/keywords').json
        self.assertEqual(len(first['options']), 20)
        self.assertEqual(len(self.helper.get('/tasks/keywords?offset=20').json['options']), 2)
        unused = [row['_id'] for row in self.keywords.find({'usage_count': 0}).sort([('usage_count', -1), ('_id', 1)])]
        ranked_unused = [row['_id'] for row in first['options'][3:]]
        self.assertEqual(ranked_unused, unused[:17])
        self.assertEqual(self.helper.get('/tasks/keywords?offset=oops').status_code, 400)

    def test_concurrent_keyword_creation_counts_both_postings(self):
        from models.task_model import record_keyword_use

        ready, worker = Barrier(2), local()

        def count_once_before_retry(selected, session):
            if not getattr(worker, 'started', False):
                worker.started = True
                ready.wait(timeout=10)
            record_keyword_use(selected, session)

        def post(browser):
            return self.post_task(browser, credits='1', keywords=['Shared Keyword']).location

        with patch('models.task_model.record_keyword_use', side_effect=count_once_before_retry):
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(list(pool.map(post, (self.creator, self.helper))), ['/dashboard', '/dashboard'])
        self.assertEqual(self.keywords.count_documents({'_id': 'shared keyword'}), 1)
        rows = self.keywords.find_one({'_id': 'shared keyword'})
        self.assertEqual((rows['usage_count'], rows['live_task_count']), (2, 2))
        self.assertEqual(self.cache.count_documents({'keywords': 'shared keyword'}), 2)

    def test_browse_all_sorts_match_modes_clearing_and_cursor_pagination(self):
        from models.task_discovery import reconcile_cache
        from routes.task_routes import BROWSE_SORTS

        now = datetime(2099, 1, 1, tzinfo=timezone.utc)
        docs = [
            {'_id': ObjectId(), 'creator_id': self.creator_id, 'title': f'Page task {i:02}',
             'credits': i % 3 + 1, 'duration': (i % 5 + 1) * 15, 'created_at': now + timedelta(minutes=i // 2),
             'deadline': now + timedelta(days=2, minutes=i // 3), 'status': 'live',
             'acceptor_id': None, 'keywords': ['coding', 'testing'] if i % 2 == 0 else ['coding']}
            for i in range(23)
        ]
        legacy = {**docs[-1], '_id': ObjectId(), 'title': 'Legacy untagged task'}
        del legacy['keywords']
        self.tasks.insert_many([*docs, legacy])
        reconcile_cache()

        def titles(data):
            return re.findall(rb'<div class="task-body">\s*<h2>([^<]+)</h2>', data)

        for key, (field, direction, _) in BROWSE_SORTS.items():
            with self.subTest(sort=key):
                ordered = sorted(docs, key=lambda task: (task[field], task['_id']), reverse=direction == -1)
                page = self.helper.get(f'/tasks/browse?keywords=coding&sort={key}')
                self.assertEqual(page.status_code, 200)
                self.assertEqual(titles(page.data), [task['title'].encode() for task in ordered[:10]])
                href = re.search(rb'href="([^"]+)" rel="next"', page.data).group(1)
                following = self.helper.get(unescape(href.decode()))
                self.assertEqual(titles(following.data), [task['title'].encode() for task in ordered[10:20]])
                final = self.helper.get(f'/tasks/browse?keywords=coding&sort={key}&page=3')
                self.assertEqual(titles(final.data), [task['title'].encode() for task in ordered[20:]])
                anchor = ordered[9]
                raw = anchor[field].isoformat() if isinstance(anchor[field], datetime) else anchor[field]
                bookmarked = self.helper.get('/tasks/browse', query_string={
                    'sort': key, 'keywords': 'coding', 'after': f"{raw}|{anchor['_id']}",
                })
                self.assertEqual(titles(bookmarked.data), [task['title'].encode() for task in ordered[10:30]])

        all_page = self.helper.get('/tasks/browse?keywords=coding&keywords=testing&match=all&per_page=all')
        self.assertEqual(len(titles(all_page.data)), 12)
        any_page = self.helper.get('/tasks/browse?keywords=coding&keywords=testing&match=any')
        self.assertEqual(len(titles(any_page.data)), 10)
        self.assertNotIn(b'Legacy untagged task', any_page.data)
        clear = re.search(rb'href="([^"]+)">Clear filters', any_page.data).group(1)
        self.assertIn(b'Legacy untagged task', self.helper.get(unescape(clear.decode())).data)
        self.assertIn(b'No available tasks match', self.helper.get('/tasks/browse?keywords=unknown').data)
        for params in ('sort=bad', 'match=bad', 'after=bad', 'keywords=%3Cbad%3E'):
            self.assertEqual(self.helper.get('/tasks/browse?' + params).status_code, 400)

    def test_cache_worker_expires_backlog_immediately_on_startup(self):
        task_id = self.live_task()
        self.make_overdue(task_id)
        with subprocess.Popen(
            [sys.executable, '-B', 'expiry_worker.py', '--interval', '60'],
            cwd=ROOT, env=self.worker_environment(), stderr=subprocess.DEVNULL,
        ) as worker:
            try:
                until = monotonic() + 12
                while (worker.poll() is None and monotonic() < until
                       and self.tasks.find_one({'_id': task_id})['status'] == 'live'):
                    sleep(0.1)
                self.assertEqual(self.tasks.find_one({'_id': task_id})['status'], 'expired')
                self.assertIsNone(self.cache.find_one({'_id': task_id}))
                self.assertEqual(self.user('Creator')['credits'], 10)
            finally:
                if worker.poll() is None:
                    worker.terminate()

    def keyword_counts(self, key='coding'):
        doc = self.keywords.find_one({'_id': key})
        return doc['usage_count'], doc['live_task_count']

    def test_live_counts_follow_authoritative_transitions_once(self):
        for i in range(4):
            self.assertEqual(self.post_task(self.creator, title=f'Counted {i}', credits='1',
                                            keywords=['Coding']).location, '/dashboard')
        ids = [self.tasks.find_one({'title': f'Counted {i}'})['_id'] for i in range(4)]
        self.assertEqual(self.keyword_counts(), (4, 4))

        self.accept(self.helper, ids[0])
        self.accept(self.helper, ids[0])
        self.assertEqual(self.keyword_counts(), (4, 3))
        self.complete(self.creator, ids[0])
        self.assertEqual(self.keyword_counts(), (4, 3))

        self.accept(self.helper, ids[1])
        self.make_overdue(ids[1])
        self.incomplete(self.creator, ids[1])
        self.assertEqual(self.keyword_counts(), (4, 2))

        self.cancel(self.creator, ids[2])
        self.cancel(self.creator, ids[2])
        self.assertEqual(self.keyword_counts(), (4, 1))
        self.make_overdue(ids[3])
        for _ in range(2):
            self.assertEqual(self.run_worker_once().returncode, 0)
        self.assertEqual(self.keyword_counts(), (4, 0))

    def test_live_counts_are_rolled_back_and_underflow_is_rejected(self):
        from models.task_model import TaskModel

        self.post_task(self.creator, keywords=['Coding'])
        task = self.tasks.find_one({})
        with patch.object(self.cache, 'delete_one', side_effect=OperationFailure('cache failure')):
            self.accept(self.helper, task['_id'])
            self.cancel(self.creator, task['_id'])
        self.assertEqual(self.keyword_counts(), (1, 1))
        self.assertEqual(self.tasks.find_one({'_id': task['_id']})['status'], 'live')
        self.keywords.update_one({'_id': 'coding'}, {'$set': {'live_task_count': 0}})
        response = self.accept(self.helper, task['_id'], follow=True)
        self.assertIn(b'live keyword count is inconsistent', response.data)
        self.cancel(self.creator, task['_id'])
        self.make_overdue(task['_id'])
        self.assertEqual(TaskModel.expire_old_tasks(datetime.now(timezone.utc)), (None, 1))
        self.assertEqual(self.user('Creator')['credits'], 7)
        self.assertEqual(self.keyword_counts(), (1, 0))
        self.assertEqual(self.tasks.find_one({'_id': task['_id']})['status'], 'live')
        self.assertEqual(self.transactions.count_documents({'task_id': task['_id']}), 1)

        self.keywords.update_one({'_id': 'coding'}, {'$set': {'live_task_count': -1}})
        response = self.post_task(self.creator, title='Should roll back', keywords=['Coding'])
        self.assertEqual(response.location, '/tasks/post')
        self.assertEqual(self.keyword_counts(), (1, -1))
        self.assertIsNone(self.tasks.find_one({'title': 'Should roll back'}))
        self.assertEqual(self.user('Creator')['credits'], 7)

    def test_concurrent_lifecycle_requests_decrement_live_count_once(self):
        from models.task_model import TaskModel, run_transaction

        self.post_task(self.creator, keywords=['Coding'])
        task_id = self.tasks.find_one({})['_id']
        ready = Barrier(2)

        def start(callback):
            ready.wait(timeout=10)
            return run_transaction(callback)

        with patch('models.task_model.run_transaction', side_effect=start):
            with ThreadPoolExecutor(max_workers=2) as pool:
                accept = pool.submit(TaskModel.accept_task, task_id, self.helper_id)
                cancel = pool.submit(self.cancel, self.creator, task_id)
                accept.result()
                cancel.result()
        self.assertIn(self.tasks.find_one({'_id': task_id})['status'], ('accepted', 'cancelled'))
        self.assertEqual(self.keyword_counts(), (1, 0))

    def test_reconciliation_uses_distinct_keywords_in_stored_live_tasks(self):
        from models.task_discovery import initialize_discovery

        for name in ('Live', 'Overdue', 'Accepted'):
            self.post_task(self.creator, title=name, credits='1', keywords=['Coding'])
        overdue = self.tasks.find_one({'title': 'Overdue'})['_id']
        stale = self.tasks.find_one({'title': 'Live'})['_id']
        self.accept(self.helper, self.tasks.find_one({'title': 'Accepted'})['_id'])
        self.make_overdue(overdue)
        self.tasks.update_one({'_id': overdue}, {'$set': {'keywords': ['coding', 'coding']}})
        self.cache.delete_one({'_id': stale})
        self.keywords.update_one({'_id': 'coding'}, {'$set': {'live_task_count': -5}})
        before = (list(self.tasks.find()), list(self.users.find()), list(self.transactions.find()))
        for _ in range(2):
            self.assertEqual(initialize_discovery(), (2, 0))
            self.assertEqual(self.keyword_counts(), (3, 2))
            self.assertEqual(self.keyword_counts('design'), (0, 0))
            self.assertEqual(self.cache.count_documents({}), 2)
        self.assertEqual((list(self.tasks.find()), list(self.users.find()), list(self.transactions.find())), before)

    def test_browse_keyword_catalogue_omits_zero_but_preserves_existing_filter(self):
        from models.task_discovery import initialize_discovery

        initialize_discovery()
        self.post_task(self.creator, keywords=['Coding'], credits='1')
        self.post_task(self.creator, keywords=['Design'], credits='1')
        all_options = self.helper.get('/tasks/keywords').json['options']
        self.assertEqual(len(all_options), 20)
        self.assertIn('bug', [option['_id'] for option in all_options])
        browse = self.helper.get('/tasks/keywords?live=1').json['options']
        self.assertEqual([(option['_id'], option['live_task_count']) for option in browse],
                         [('coding', 1), ('design', 1)])
        self.cancel(self.creator, self.tasks.find_one({'keywords': 'coding'})['_id'])
        browse = self.helper.get('/tasks/keywords?live=1&q=cod').json['options']
        self.assertEqual(browse, [])
        results = self.helper.get('/tasks/browse?keywords=coding')
        self.assertIn(b'value="coding"', results.data)
        self.assertIn(b'No available tasks match the selected keywords.', results.data)
        self.assertEqual(self.keyword_counts(), (1, 0))

    def test_duration_validation_persists_minutes_and_escapes_modal_text(self):
        for value in (None, '', '0', '-1', '2.5', '2 hours', '1e2', str(2**53)):
            with self.subTest(duration=value):
                self.assertEqual(self.post_task(self.creator, duration=value).location, '/tasks/post')
                self.assertEqual(self.tasks.count_documents({}), 0)
                self.assertEqual(self.user('Creator')['credits'], 10)
        description = 'First paragraph.\\n\\n<b>Display this text literally.</b>'
        self.assertEqual(self.post_task(self.creator, duration='25', description=description).location, '/dashboard')
        task = self.tasks.find_one({})
        self.assertIsInstance(task['duration'], int)
        self.assertEqual(task['duration'], 25)
        self.assertEqual(self.cache.find_one({'_id': task['_id']})['duration'], 25)
        browse = self.helper.get('/tasks/browse')
        self.assertIn(b'25 minutes', browse.data)
        self.assertIn(b'View Description', browse.data)
        self.assertNotIn(b'Display this text literally.', browse.data)
        detail_url = f"/tasks/{task['_id']}/description"
        data = self.helper.get(detail_url)
        self.assertEqual(data.json, {'description': description})
        self.assertEqual(data.headers['Cache-Control'], 'no-store')
        self.cancel(self.creator, task['_id'])
        self.assertEqual(self.helper.get(detail_url).status_code, 404)
        self.assertEqual(self.creator.get(detail_url).json, {'description': description})
        self.assertEqual(browse.data.count(b'id="task-description"'), 1)
