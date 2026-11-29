from django.test import TestCase
from django.db import IntegrityError, transaction
from .models import User

class UserModelTests(TestCase):
    def test_email_is_normalised(self):
        user = User.objects.create_user(email="  Walter.Example@Example.COM ", password="StrongPass!234")
        self.assertEqual(user.email, "walter.example@example.com")

    def test_email_is_login_identifier(self):
        self.assertEqual(User.USERNAME_FIELD, "email")

    def test_case_variant_email_is_rejected(self):
        User.objects.create_user(email="person@example.com", password="StrongPass!234")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(email="PERSON@example.com", password="StrongPass!234")
