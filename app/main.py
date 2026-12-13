from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from app.database import engine, Base, get_db
from app.models import User, Event, Booking

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Event Ticket Booking System")
SECRET_KEY = "incubyte-secret-key"
ALGORITHM = "HS256"
security = HTTPBearer()

class UserCreate(BaseModel):
    username: str
    password: str
    is_admin: bool = False

class UserLogin(BaseModel):
    username: str
    password: str

class EventCreate(BaseModel):
    event_code: str
    name: str
    venue: str
    category: str
    event_datetime: datetime
    ticket_price: float
    seats_available: int

class EventUpdate(BaseModel):
    event_code: Optional[str] = None
    name: Optional[str] = None
    venue: Optional[str] = None
    category: Optional[str] = None
    event_datetime: Optional[datetime] = None
    ticket_price: Optional[float] = None
    seats_available: Optional[int] = None

class BookRequest(BaseModel):
    tickets: int

class AddSeatsRequest(BaseModel):
    seats: int

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.query(User).filter(User.username == payload.get("sub")).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid user")
        return user
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

def get_admin_user(current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user

@app.post("/api/auth/register", status_code=201)
def register(user: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    hashed = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    new_user = User(username=user.username, hashed_password=hashed, is_admin=user.is_admin)
    db.add(new_user)
    db.commit()
    return {"message": "User registered successfully"}

@app.post("/api/auth/login")
def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    if not db_user or not bcrypt.checkpw(user.password.encode('utf-8'), db_user.hashed_password.encode('utf-8')):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode(
        {"sub": db_user.username, "exp": datetime.now(timezone.utc) + timedelta(hours=24)},
        SECRET_KEY,
        algorithm=ALGORITHM
    )
    return {"access_token": token, "token_type": "bearer"}

@app.post("/api/events", status_code=201)
def create_event(event: EventCreate, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    if db.query(Event).filter(Event.event_code == event.event_code).first():
        raise HTTPException(status_code=400, detail="Event code must be unique")
    new_event = Event(**event.model_dump())
    db.add(new_event)
    db.commit()
    db.refresh(new_event)
    return new_event

@app.get("/api/events")
def list_upcoming_events(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return db.query(Event).filter(Event.event_datetime >= now).all()

@app.get("/api/events/search")
def search_events(
    name: Optional[str] = None,
    venue: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    query = db.query(Event)
    if name:
        query = query.filter(Event.name.ilike(f"%{name}%"))
    if venue:
        query = query.filter(Event.venue.ilike(f"%{venue}%"))
    if category:
        query = query.filter(Event.category.ilike(f"%{category}%"))
    if min_price is not None:
        query = query.filter(Event.ticket_price >= min_price)
    if max_price is not None:
        query = query.filter(Event.ticket_price <= max_price)
    return query.all()

@app.put("/api/events/{event_id}")
def update_event(event_id: int, updates: EventUpdate, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if updates.event_code and updates.event_code != event.event_code:
        if db.query(Event).filter(Event.event_code == updates.event_code).first():
            raise HTTPException(status_code=400, detail="Event code already exists")
    for key, val in updates.model_dump(exclude_unset=True).items():
        setattr(event, key, val)
    db.commit()
    db.refresh(event)
    return event

@app.delete("/api/events/{event_id}")
def delete_event(event_id: int, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    db.delete(event)
    db.commit()
    return {"message": "Event deleted"}

@app.post("/api/events/{event_id}/add-seats")
def add_seats(event_id: int, req: AddSeatsRequest, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    if req.seats < 1:
        raise HTTPException(status_code=400, detail="Seats must be at least 1")
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    event.seats_available += req.seats
    db.commit()
    db.refresh(event)
    return event

@app.post("/api/events/{event_id}/book", status_code=201)
def book_tickets(event_id: int, req: BookRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if req.tickets < 1:
        raise HTTPException(status_code=400, detail="Tickets must be at least 1")
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if event.event_datetime < now:
        raise HTTPException(status_code=400, detail="Cannot book past events")
    if req.tickets > event.seats_available:
        raise HTTPException(status_code=400, detail="Not enough seats available")

    event.seats_available -= req.tickets
    booking = Booking(
        user_id=user.id,
        event_id=event.id,
        tickets=req.tickets,
        total_price=event.ticket_price * req.tickets,
        status="confirmed"
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking

@app.get("/api/bookings/me")
def my_bookings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Booking).filter(Booking.user_id == user.id).all()

@app.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking or booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")
    if booking.status == "cancelled":
        raise HTTPException(status_code=400, detail="Booking is already cancelled")
    event = db.query(Event).filter(Event.id == booking.event_id).first()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if event and event.event_datetime < now:
        raise HTTPException(status_code=400, detail="Cannot cancel after event has started")

    booking.status = "cancelled"
    if event:
        event.seats_available += booking.tickets
    db.commit()
    db.refresh(booking)
    return booking
