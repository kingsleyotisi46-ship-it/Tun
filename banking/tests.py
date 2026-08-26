from django.test import TestCase, Client
from django.urls import reverse
import json

from .models import CustomUser, FakeAccount


def make_user(email="user@test.com", role="user", password="pass"):
    u = CustomUser.objects.create_user(username=email, email=email, password=password, role=role)
    return u


def make_admin(email="admin@test.com", password="pass"):
    return make_user(email=email, role="admin", password=password)


class FakeAccountModelTests(TestCase):
    def test_str(self):
        fa = FakeAccount(account_number="1234567890", account_name="Acme Corp")
        self.assertEqual(str(fa), "Acme Corp (1234567890)")

    def test_unique_account_number(self):
        FakeAccount.objects.create(account_number="111", account_name="Alpha Ltd")
        with self.assertRaises(Exception):
            FakeAccount.objects.create(account_number="111", account_name="Beta Ltd")

    def test_default_active(self):
        fa = FakeAccount.objects.create(account_number="222", account_name="Beta Corp")
        self.assertTrue(fa.is_active)


class LookupAccountAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = make_user()
        self.client.login(username="user@test.com", password="pass")
        FakeAccount.objects.create(
            account_number="0123456789",
            account_name="Delight Companies Limited",
            bank_name="Offshore FinTech",
            is_active=True,
        )
        FakeAccount.objects.create(
            account_number="9999999999",
            account_name="Inactive Corp",
            bank_name="Other Bank",
            is_active=False,
        )

    def _get(self, number=""):
        url = reverse("lookup_account_api")
        return self.client.get(url, {"account_number": number})

    def test_found_active(self):
        r = self._get("0123456789")
        self.assertEqual(r.status_code, 200)
        data = json.loads(r.content)
        self.assertTrue(data["found"])
        self.assertEqual(data["account_name"], "Delight Companies Limited")
        self.assertEqual(data["bank_name"], "Offshore FinTech")

    def test_not_found(self):
        r = self._get("0000000000")
        data = json.loads(r.content)
        self.assertFalse(data["found"])

    def test_inactive_not_returned(self):
        r = self._get("9999999999")
        data = json.loads(r.content)
        self.assertFalse(data["found"])

    def test_empty_number(self):
        r = self._get("")
        data = json.loads(r.content)
        self.assertFalse(data["found"])

    def test_unauthenticated_redirects(self):
        c = Client()
        url = reverse("lookup_account_api")
        r = c.get(url, {"account_number": "0123456789"})
        self.assertEqual(r.status_code, 302)


class AdminPanelFakeAccountTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = make_admin()
        self.user = make_user()
        self.client.login(username="admin@test.com", password="pass")

    def test_admin_panel_shows_fake_accounts(self):
        FakeAccount.objects.create(account_number="111", account_name="Alpha Ltd")
        r = self.client.get(reverse("admin_panel"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Alpha Ltd")
        self.assertContains(r, "111")

    def test_add_fake_account(self):
        r = self.client.post(
            reverse("admin_panel"),
            {
                "action": "add_fake_account",
                "account_number": "TEST001",
                "account_name": "Test Corp",
                "bank_name": "Offshore FinTech",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(FakeAccount.objects.filter(account_number="TEST001").exists())

    def test_add_duplicate_account_number_shows_error(self):
        FakeAccount.objects.create(account_number="DUP001", account_name="First")
        r = self.client.post(
            reverse("admin_panel"),
            {
                "action": "add_fake_account",
                "account_number": "DUP001",
                "account_name": "Second",
                "bank_name": "Offshore FinTech",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(FakeAccount.objects.filter(account_number="DUP001").count(), 1)

    def test_delete_fake_account(self):
        fa = FakeAccount.objects.create(account_number="DEL001", account_name="Delete Me")
        r = self.client.post(
            reverse("admin_panel"),
            {
                "action": "delete_fake_account",
                "fa_id": fa.id,
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(FakeAccount.objects.filter(id=fa.id).exists())

    def test_toggle_fake_account_active(self):
        fa = FakeAccount.objects.create(account_number="TOG001", account_name="Toggle Me", is_active=True)
        self.client.post(
            reverse("admin_panel"),
            {
                "action": "toggle_fake_account",
                "fa_id": fa.id,
            },
        )
        fa.refresh_from_db()
        self.assertFalse(fa.is_active)

    def test_non_admin_cannot_access(self):
        c2 = Client()
        c2.login(username="user@test.com", password="pass")
        r = c2.get(reverse("admin_panel"))
        self.assertEqual(r.status_code, 302)

    def test_add_requires_account_name(self):
        self.client.post(
            reverse("admin_panel"),
            {
                "action": "add_fake_account",
                "account_number": "MISSING001",
                "account_name": "",
                "bank_name": "Offshore FinTech",
            },
            follow=True,
        )
        self.assertFalse(FakeAccount.objects.filter(account_number="MISSING001").exists())
