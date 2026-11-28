from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase


class SessionTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_guest_session(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["user"])
        self.assertTrue(response.json()["csrfToken"])
        self.assertIn("no-store", response.headers["Cache-Control"])

    def sign_in(self, token, username="visitor", password="test-password"):
        return self.client.post(
            "/api/auth/login/", {"username": username, "password": password},
            content_type="application/json", HTTP_X_CSRFTOKEN=token,
        )

    def test_session_lifecycle_and_independent_flags(self):
        user = get_user_model().objects.create_user("visitor", password="test-password")
        for staff, superuser in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(staff=staff, superuser=superuser):
                user.is_staff, user.is_superuser = staff, superuser
                user.save(update_fields=["is_staff", "is_superuser"])
                token = self.client.get("/api/auth/me/").json()["csrfToken"]
                response = self.sign_in(token)
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["Cache-Control"])
                expected = {"id": user.pk, "username": user.username, "is_staff": staff, "is_superuser": superuser}
                self.assertEqual(response.json()["user"], expected)
                self.assertEqual(self.client.get("/api/auth/me/").json()["user"], expected)
                cookie = response.cookies[settings.SESSION_COOKIE_NAME]
                self.assertTrue(cookie["httponly"])
                previous = Client()
                previous.cookies[settings.SESSION_COOKIE_NAME] = cookie.value
                self.assertEqual(self.client.post("/api/auth/logout/").status_code, 403)
                self.assertEqual(self.client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 403)
                self.assertEqual(self.client.get("/api/auth/me/").json()["user"], expected)
                signed_out = self.client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=response.json()["csrfToken"])
                self.assertEqual(signed_out.status_code, 200)
                self.assertIsNone(signed_out.json()["user"])
                self.assertIsNone(previous.get("/api/auth/me/").json()["user"])

    def test_invalid_credentials_and_csrf(self):
        user = get_user_model().objects.create_user("visitor", password="test-password")
        token = self.client.get("/api/auth/me/").json()["csrfToken"]
        self.assertEqual(self.sign_in("").status_code, 403)
        self.assertIsNone(self.client.get("/api/auth/me/").json()["user"])
        wrong = self.sign_in(token, password="wrong")
        missing = self.sign_in(token, username="missing")
        user.is_active = False
        user.save(update_fields=["is_active"])
        inactive = self.sign_in(token)
        for response in (wrong, missing, inactive):
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json(), wrong.json())
        self.assertIsNone(self.client.get("/api/auth/me/").json()["user"])
