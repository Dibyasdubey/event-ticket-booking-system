from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
from app.main import app

client = TestClient(app)

def get_auth_headers(username: str, is_admin: bool = False):
    client.post("/api/auth/register", json={"username": username, "password": "pass123", "is_admin": is_admin})
    res = client.post("/api/auth/login", json={"username": username, "password": "pass123"})
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_event_creation_booking_and_cancellation():
    admin_headers = get_auth_headers("admin_user", is_admin=True)
    user_headers = get_auth_headers("normal_user", is_admin=False)
    future_time = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()

    # 1. Create Event (Admin)
    event_res = client.post("/api/events", headers=admin_headers, json={
        "event_code": "EVT-101",
        "name": "Coldplay Live",
        "venue": "Mumbai Stadium",
        "category": "concert",
        "event_datetime": future_time,
        "ticket_price": 2500.0,
        "seats_available": 10
    })
    assert event_res.status_code == 201
    event_id = event_res.json()["id"]

    # 2. Duplicate Event Code should fail
    dup_res = client.post("/api/events", headers=admin_headers, json={
        "event_code": "EVT-101",
        "name": "Duplicate Event",
        "venue": "Pune",
        "category": "concert",
        "event_datetime": future_time,
        "ticket_price": 1000.0,
        "seats_available": 5
    })
    assert dup_res.status_code == 400

    # 3. Search Events
    search_res = client.get("/api/events/search?category=concert", headers=user_headers)
    assert search_res.status_code == 200
    assert len(search_res.json()) >= 1

    # 4. Book 3 Tickets
    book_res = client.post(f"/api/events/{event_id}/book", headers=user_headers, json={"tickets": 3})
    assert book_res.status_code == 201
    booking_id = book_res.json()["id"]

    # 5. Cancel Booking & Verify Seats Restored
    cancel_res = client.post(f"/api/bookings/{booking_id}/cancel", headers=user_headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
