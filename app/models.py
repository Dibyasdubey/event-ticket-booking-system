from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime
from datetime import datetime, timezone
from app.database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    is_admin = Column(Boolean, default=False)

class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, index=True)
    event_code = Column(String, unique=True, index=True)
    name = Column(String)
    venue = Column(String)
    category = Column(String)
    event_datetime = Column(DateTime)
    ticket_price = Column(Float)
    seats_available = Column(Integer)

class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    event_id = Column(Integer, ForeignKey("events.id"))
    tickets = Column(Integer)
    total_price = Column(Float)
    booked_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status = Column(String, default="confirmed")
