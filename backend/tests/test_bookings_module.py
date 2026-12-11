import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.routes import chat as chat_routes


class _FakeDocSnap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else {}


class _FakeDocRef:
    def __init__(self, store, doc_id):
        self._store = store
        self.id = doc_id

    def get(self):
        return _FakeDocSnap(self.id, self._store.get(self.id))

    def set(self, payload, merge=False):
        if merge and self.id in self._store:
            merged = dict(self._store[self.id])
            merged.update(payload)
            self._store[self.id] = merged
        else:
            self._store[self.id] = dict(payload)

    def update(self, payload):
        if self.id in self._store:
            updated = dict(self._store[self.id])
            updated.update(payload)
            self._store[self.id] = updated

    def delete(self):
        self._store.pop(self.id, None)


class _FakeQuery:
    def __init__(self, store, filters=None):
        self._store = store
        self._filters = filters or []

    def where(self, field, op, value):
        return _FakeQuery(self._store, self._filters + [(field, op, value)])

    def stream(self):
        results = []
        for doc_id, data in list(self._store.items()):
            matched = True
            for field, op, value in self._filters:
                if op == "==" and data.get(field) != value:
                    matched = False
                    break
            if matched:
                results.append(_FakeDocSnap(doc_id, data))
        return results


class _FakeCollection(_FakeQuery):
    def __init__(self, store):
        super().__init__(store)
        self._counter = 0

    def document(self, doc_id=None):
        if doc_id is None:
            self._counter += 1
            doc_id = f"doc_{len(self._store) + self._counter}"
        return _FakeDocRef(self._store, doc_id)


class FakeFirestoreDB:
    def __init__(self):
        self.collections = {
            "bookings": {},
            "trips": {},
            "budget": {},
            "chat_conversations": {},
            "users": {},
        }

    def collection(self, name):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


class BookingsModuleTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.db = FakeFirestoreDB()
        self.db.collections["trips"]["trip_u1"] = {
            "user_id": "user_1",
            "title": "Visakhapatnam Family Trip",
            "origin": "Vijayawada",
            "destination": "Visakhapatnam",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
            "travelers": 2,
            "transport": "Train",
            "budget": 15000,
            "currency": "INR",
        }
        self.db.collections["trips"]["trip_u2"] = {
            "user_id": "user_2",
            "title": "Goa Trip",
            "destination": "Goa",
            "budget": 20000,
            "currency": "INR",
        }

    def _request(self, method, path, uid="user_1", **kwargs):
        headers = {"Authorization": f"Bearer token_{uid}"}
        with patch("app.middleware.auth.is_firebase_initialized", return_value=True), \
             patch("firebase_admin.auth.verify_id_token", return_value={"uid": uid, "email": f"{uid}@example.com"}), \
             patch("app.routes.bookings.get_db", return_value=self.db), \
             patch("app.routes.budget.get_db", return_value=self.db), \
             patch("app.routes.chat.get_db", return_value=self.db), \
             patch("app.services.booking_service.get_db", return_value=self.db), \
             patch("app.utils.firestore.get_db", return_value=self.db):
            return getattr(self.client, method)(path, headers=headers, **kwargs)

    def test_all_six_categories_create_list_update_delete_and_pdf(self):
        categories = [
            ("flight", "IndiGo 6E 512", "IndiGo", 4200, "confirmed"),
            ("train", "Vande Bharat Express", "IRCTC", 1800, "confirmed"),
            ("bus", "APSRTC Garuda", "APSRTC", 900, "pending_confirmation"),
            ("hotel", "Novotel Varun Beach", "Novotel", 5500, "confirmed"),
            ("cab", "Station Pickup Cab", "Ola", 450, "planned"),
            ("experience", "Submarine Museum Entry", "VMRDA", 300, "completed"),
        ]
        created_ids = []
        for b_type, title, provider, amount, status in categories:
            resp = self._request(
                "post",
                "/api/bookings",
                json={
                    "booking_type": b_type,
                    "trip_id": "trip_u1",
                    "title": title,
                    "provider_name": provider,
                    "booking_reference": f"REF-{b_type.upper()}-1234",
                    "origin": "Vijayawada",
                    "destination": "Visakhapatnam",
                    "start_date": "2026-12-20",
                    "passenger_count": 2,
                    "amount": amount,
                    "currency": "INR",
                    "status": status,
                    "external_url": "https://www.irctc.co.in/nget/train-search",
                    "details": {
                        "seat": "C4-21",
                        "password": "should-be-stripped",
                        "card_number": "4111-should-be-stripped",
                    },
                },
            )
            self.assertEqual(resp.status_code, 201)
            data = resp.get_json()["data"]
            created_ids.append(data["id"])
            self.assertEqual(data["booking_type"], b_type)
            self.assertEqual(data["currency"], "INR")
            self.assertNotIn("password", data["details"])
            self.assertNotIn("card_number", data["details"])

        # Summary & budget verification:
        # planned cab (450) is estimated only, NOT in actual expenses
        # actual = 4200 + 1800 + 900 + 5500 + 300 = 12700
        summary_resp = self._request("get", "/api/bookings/summary?trip_id=trip_u1")
        self.assertEqual(summary_resp.status_code, 200)
        summary = summary_resp.get_json()["data"]
        self.assertEqual(summary["total_bookings"], 6)
        self.assertEqual(summary["confirmed_bookings"], 3)
        self.assertEqual(summary["estimated_reservation_expenses"], 450.0)
        self.assertEqual(summary["actual_booking_expenses"], 12700.0)
        self.assertEqual(summary["transportation_expenses"], 6900.0)
        self.assertEqual(summary["accommodation_expenses"], 5500.0)
        self.assertEqual(summary["experience_expenses"], 300.0)
        self.assertEqual(summary["original_trip_budget"], 15000.0)
        self.assertEqual(summary["remaining_budget"], 2300.0)

        # Budget endpoint must reflect same non-duplicated totals
        budget_resp = self._request("get", "/api/budget?trip_id=trip_u1")
        self.assertEqual(budget_resp.status_code, 200)
        budget_data = budget_resp.get_json()["data"]
        self.assertEqual(budget_data["total_spent"], 12700.0)
        self.assertEqual(budget_data["remaining_budget"], 2300.0)

        # Update train to cancelled with non_refundable_cost=250 (replaces 1800 -> 250)
        train_id = created_ids[1]
        upd_resp = self._request(
            "put",
            f"/api/bookings/{train_id}",
            json={"status": "cancelled", "non_refundable_cost": 250},
        )
        self.assertEqual(upd_resp.status_code, 200)
        summary_after_cancel = self._request("get", "/api/bookings/summary?trip_id=trip_u1").get_json()["data"]
        self.assertEqual(summary_after_cancel["actual_booking_expenses"], 11150.0)

        # PDF generation works in memory
        pdf_resp = self._request("get", f"/api/bookings/{created_ids[0]}/pdf")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp.mimetype, "application/pdf")
        self.assertTrue(pdf_resp.data.startswith(b"%PDF"))

        # Delete hotel booking and ensure no duplicate/stale expense remains
        hotel_id = created_ids[3]
        del_resp = self._request("delete", f"/api/bookings/{hotel_id}")
        self.assertEqual(del_resp.status_code, 200)
        summary_after_delete = self._request("get", "/api/bookings/summary?trip_id=trip_u1").get_json()["data"]
        self.assertEqual(summary_after_delete["total_bookings"], 5)
        self.assertEqual(summary_after_delete["accommodation_expenses"], 0.0)
        self.assertEqual(summary_after_delete["actual_booking_expenses"], 5650.0)

    def test_ownership_isolation_and_trip_ownership_checks(self):
        # User 1 creates a booking
        create_resp = self._request(
            "post",
            "/api/bookings",
            uid="user_1",
            json={
                "booking_type": "hotel",
                "trip_id": "trip_u1",
                "title": "User 1 Hotel",
                "amount": 3000,
                "status": "confirmed",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        booking_id = create_resp.get_json()["data"]["id"]

        # User 2 cannot read, update, delete, or download PDF of User 1's booking
        self.assertEqual(self._request("get", f"/api/bookings/{booking_id}", uid="user_2").status_code, 403)
        self.assertEqual(self._request("put", f"/api/bookings/{booking_id}", uid="user_2", json={"title": "Hacked"}).status_code, 403)
        self.assertEqual(self._request("delete", f"/api/bookings/{booking_id}", uid="user_2").status_code, 403)
        self.assertEqual(self._request("get", f"/api/bookings/{booking_id}/pdf", uid="user_2").status_code, 403)

        # User 1 cannot link a booking to User 2's trip
        cross_trip = self._request(
            "post",
            "/api/bookings",
            uid="user_1",
            json={
                "booking_type": "train",
                "trip_id": "trip_u2",
                "title": "Unauthorized Link",
                "amount": 500,
            },
        )
        self.assertEqual(cross_trip.status_code, 403)

        # User 2 cannot read User 1's trip bookings
        self.assertEqual(self._request("get", "/api/bookings/trip/trip_u1", uid="user_2").status_code, 403)

    def test_validation_rejects_bad_urls_negative_amounts_and_bad_dates(self):
        bad_url = self._request(
            "post",
            "/api/bookings",
            json={"booking_type": "flight", "title": "Bad URL", "external_url": "javascript:alert(1)"},
        )
        self.assertEqual(bad_url.status_code, 400)

        neg_amt = self._request(
            "post",
            "/api/bookings",
            json={"booking_type": "bus", "title": "Neg Amt", "amount": -50},
        )
        self.assertEqual(neg_amt.status_code, 400)

        bad_dates = self._request(
            "post",
            "/api/bookings",
            json={
                "booking_type": "hotel",
                "title": "Bad Dates",
                "start_date": "2026-12-25",
                "end_date": "2026-12-20",
            },
        )
        self.assertEqual(bad_dates.status_code, 400)

    def test_legacy_booking_document_normalization(self):
        self.db.collections["bookings"]["legacy_1"] = {
            "user_id": "user_1",
            "trip_id": "trip_u1",
            "title": "Legacy Train Booking",
            "type": "train",
            "reference": "PNR9876543210",
            "provider": "IRCTC",
            "date": "2026-12-20",
            "amount": 1200,
            "currency": "INR",
            "status": "confirmed",
        }
        resp = self._request("get", "/api/bookings")
        self.assertEqual(resp.status_code, 200)
        items = resp.get_json()["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["booking_type"], "train")
        self.assertEqual(items[0]["provider_name"], "IRCTC")
        self.assertEqual(items[0]["booking_reference"], "PNR9876543210")
        self.assertEqual(items[0]["masked_reference"], "••••••3210")

    def test_booking_assistant_chat_uses_only_authenticated_user_context(self):
        self.db.collections["bookings"]["b_u1"] = {
            "user_id": "user_1",
            "trip_id": "trip_u1",
            "booking_type": "hotel",
            "title": "Beachside Stay",
            "provider_name": "Novotel",
            "amount": 5000,
            "currency": "INR",
            "status": "confirmed",
        }
        self.db.collections["bookings"]["b_u2"] = {
            "user_id": "user_2",
            "trip_id": "trip_u2",
            "booking_type": "flight",
            "title": "Secret User2 Flight",
            "amount": 9000,
            "currency": "INR",
            "status": "confirmed",
        }

        captured_contexts = []

        def fake_assistant(message, user_name, context=None):
            captured_contexts.append(context)
            return "You have INR 10,000 remaining after your Beachside Stay reservation."

        with patch.object(chat_routes, "_generate_assistant_response", side_effect=fake_assistant):
            resp = self._request(
                "post",
                "/api/chat/message",
                uid="user_1",
                json={
                    "message": "How much of my budget remains after booking accommodation?",
                    "context": {"mode": "booking_assistant", "trip_id": "trip_u1"},
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(captured_contexts), 1)
        ctx_str = str(captured_contexts[0])
        self.assertIn("Beachside Stay", ctx_str)
        self.assertNotIn("Secret User2 Flight", ctx_str)
        self.assertEqual(captured_contexts[0]["booking_summary"]["remaining_budget"], 10000.0)


if __name__ == "__main__":
    unittest.main()
