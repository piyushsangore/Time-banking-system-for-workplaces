from datetime import datetime, timezone

import bcrypt
from bson import ObjectId

from database import run_transaction, users_collection
from models.credit_model import record_credit


class UserModel:
    def __init__(self, data: dict):
        self.data = data

    @property
    def _id(self):
        return self.data.get('_id')

    @property
    def password_hash(self):
        return self.data.get('password_hash', '')

    @staticmethod
    def _hash_password(password: str) -> str:
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')

    @classmethod
    def create_user(cls, name: str, email: str, password: str):
        user_doc = {
            '_id': ObjectId(),
            'name': name,
            'email': email.lower().strip(),
            'password_hash': cls._hash_password(password),
            'credits': 10,
            'created_tasks': [],
            'accepted_tasks': [],
            'created_at': datetime.now(timezone.utc),
        }
        def register(session):
            users_collection.insert_one(user_doc, session=session)
            record_credit(user_doc['_id'], None, 'registration_bonus', 10, user_doc['credits'], session)

        run_transaction(register)
        return cls(user_doc)

    @classmethod
    def find_user_by_email(cls, email: str):
        user_doc = users_collection.find_one({'email': email.lower().strip()})
        return cls(user_doc) if user_doc else None

    def verify_password(self, password: str) -> bool:
        if not self.password_hash:
            return False
        return bcrypt.checkpw(
            password.encode('utf-8'),
            self.password_hash.encode('utf-8'),
        )
