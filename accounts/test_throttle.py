from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import LoginEvent


class LoginThrottleTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser("boss", "boss@example.com", "right-pw-123!")

    def panel(self, password):
        return self.client.post(reverse("dashboard:login"), {"username": "boss", "password": password})

    def test_locked_after_five_failures_even_with_the_right_password(self):
        for _ in range(5):
            self.panel("wrong")
        self.assertEqual(self.panel("right-pw-123!").status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(LoginEvent.objects.count(), 5)     # refused attempts do not extend the lock

    def test_success_is_recorded_and_resets_the_count(self):
        for _ in range(4):
            self.panel("wrong")
        self.assertEqual(self.panel("right-pw-123!").status_code, 302)
        self.assertEqual(LoginEvent.objects.filter(success=True).count(), 1)
        self.client.logout()
        for _ in range(4):
            self.panel("wrong")
        self.assertEqual(self.panel("right-pw-123!").status_code, 302)

    def test_admin_login_is_protected_too(self):
        for _ in range(5):
            self.client.post("/admin/login/", {"username": "boss", "password": "wrong"})
        self.client.post("/admin/login/", {"username": "boss", "password": "right-pw-123!"})
        self.assertNotIn("_auth_user_id", self.client.session)
