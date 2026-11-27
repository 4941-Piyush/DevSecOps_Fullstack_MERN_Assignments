import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./support.db')
SECRET_KEY = os.getenv('SECRET_KEY', '')
if not SECRET_KEY:
    raise RuntimeError('Set SECRET_KEY to a long random value')
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {})
if DATABASE_URL.startswith('sqlite'):
    @event.listens_for(engine, 'connect')
    def enable_foreign_keys(connection, record):
        connection.execute('PRAGMA foreign_keys=ON')
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
logging.basicConfig(level=logging.INFO, format='%(message)s')
log = logging.getLogger('support')

def now(): return datetime.now(timezone.utc)
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(20), default='customer')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    status: Mapped[str] = mapped_column(String(30))
    delivery_date: Mapped[date] = mapped_column(Date)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    category: Mapped[str] = mapped_column(String(40))
    item: Mapped[str] = mapped_column(String(150))
class Ticket(Base):
    __tablename__ = 'tickets'
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey('orders.id'), nullable=True)
    subject: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default='open', index=True)
    priority: Mapped[str] = mapped_column(String(20), default='normal')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
class Message(Base):
    __tablename__ = 'messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey('tickets.id'), index=True)
    sender_type: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
class Refund(Base):
    __tablename__ = 'refunds'
    __table_args__ = (UniqueConstraint('order_id', name='uq_refund_order'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey('tickets.id'), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30))
    requested_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
class Escalation(Base):
    __tablename__ = 'escalations'
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey('tickets.id'), index=True)
    refund_id: Mapped[Optional[int]] = mapped_column(ForeignKey('refunds.id'), nullable=True, unique=True)
    summary: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str] = mapped_column(String(30), default='pending')
    internal_note: Mapped[str] = mapped_column(Text, default='')
    assigned_to: Mapped[Optional[int]] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
class Audit(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    event: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

Base.metadata.create_all(engine)
# Calculate customer-facing references over the full history before applying
# search/status filters. Database IDs remain the keys for URLs and relations.
ticket_numbers = select(
    Ticket.id.label('ticket_id'),
    func.row_number().over(partition_by=Ticket.customer_id, order_by=Ticket.id).label('ticket_number'),
).subquery()
refund_numbers = select(
    Refund.id.label('refund_id'),
    func.row_number().over(partition_by=Refund.requested_by, order_by=Refund.id).label('refund_number'),
).subquery()
app = FastAPI(title='Support Desk API', version='1.0.0', root_path=os.getenv('ROOT_PATH', ''))
def db():
    with SessionLocal() as session: yield session
@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException): return JSONResponse(status_code=exc.status_code, content={'error': str(exc.detail)})
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={'error': 'Invalid request: ' + '; '.join(error['msg'] for error in exc.errors())})
@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.error(json.dumps({'event': 'request_failed', 'type': type(exc).__name__}))
    return JSONResponse(status_code=500, content={'error': 'An unexpected error occurred. Please try again.'})
def hash_password(password):
    salt = secrets.token_hex(16)
    return salt + '$' + hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 310000).hex()
def verify_password(password, stored):
    salt, digest = stored.split('$')
    return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 310000).hex(), digest)
def token(user):
    payload = base64.urlsafe_b64encode(json.dumps({'sub': user.id, 'exp': int(time.time()) + 28800}).encode()).decode().rstrip('=')
    return payload + '.' + hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
def current_user(authorization: str = Header(default=''), session: Session = Depends(db)):
    try:
        payload, sig = authorization.removeprefix('Bearer ').split('.')
        if not hmac.compare_digest(sig, hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()): raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        if data['exp'] <= time.time(): raise ValueError()
        user = session.get(User, data['sub'])
        if not user: raise ValueError()
        return user
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeDecodeError): raise HTTPException(401, 'Authentication required')
def staff(user: User = Depends(current_user)):
    if user.role not in ('staff', 'admin'): raise HTTPException(403, 'Staff access required')
    return user
def row(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name != 'password_hash'}

def ticket_row(session, ticket):
    number = session.scalar(select(ticket_numbers.c.ticket_number).where(ticket_numbers.c.ticket_id == ticket.id))
    return {**row(ticket), 'ticket_number': number}

def refund_row(session, refund):
    number = session.scalar(select(refund_numbers.c.refund_number).where(refund_numbers.c.refund_id == refund.id))
    return {**row(refund), 'refund_number': number}
def ticket_for(session, tid, user, lock=False):
    ticket = session.scalar(select(Ticket).where(Ticket.id == tid).with_for_update()) if lock else session.get(Ticket, tid)
    if not ticket or (user.role == 'customer' and ticket.customer_id != user.id): raise HTTPException(404, 'Ticket not found')
    return ticket
def order_for(session, oid, customer_id):
    order = session.get(Order, oid)
    if not order or order.customer_id != customer_id: raise HTTPException(404, 'Order not found')
    return order
def audit(session, actor, event, rid):
    session.add(Audit(actor_id=actor, event=event, resource_id=rid))
    log.info(json.dumps({'event': event, 'resource_id': rid}))
def policy(category):
    policies = json.loads(Path(__file__).with_name('policy.json').read_text())
    if category not in policies: raise HTTPException(400, 'No return policy is available for this category')
    return policies[category]

def escalate_to_human(session, user, ticket, summary, priority='normal'):
    escalation = Escalation(ticket_id=ticket.id, summary=summary[:2000], priority=priority)
    session.add(escalation)
    ticket.status = 'escalated'
    ticket.priority = priority
    audit(session, user.id, 'escalation_created', ticket.id)
    return escalation

def order_reply(order, return_policy):
    return (
        f'**Order #{order.id}**\n\n'
        f'- **Item:** {order.item}\n'
        f'- **Category:** {order.category.capitalize()}\n'
        f'- **Status:** {order.status.replace("_", " ")}\n'
        f'- **Delivery date:** {order.delivery_date.strftime("%d %b %Y")}\n'
        f'- **Order total:** ₹{order.total_amount:,.2f}\n\n'
        f'**Return policy**\n{return_policy["description"]}\n\n'
        '**Request a refund**\n'
        'Use the refund form below, or send a message in this format:\n'
        '`refund amount 100 reason item damaged`\n\n'
        'Every refund request requires staff approval. All refunds are simulated.'
    )

def refund_reply(refund):
    outcomes = {
        'pending_review': 'Your request is waiting for staff approval. The refund has not been processed.',
        'processed': 'Your simulated refund has been processed.',
        'rejected': 'Your request was declined. The refund has not been processed.',
    }
    return (
        f'**Refund request #{refund.id}**\n\n'
        f'- **Order:** #{refund.order_id}\n'
        f'- **Amount:** ₹{refund.amount:,.2f}\n'
        f'- **Status:** {refund.status.replace("_", " ")}\n\n'
        f'{outcomes.get(refund.status, "You can track this request in the refund details below.")}\n\n'
        'This is a simulation; no money is transferred.'
    )

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
class Register(Credentials): name: str = Field(min_length=1, max_length=100)
class TicketIn(BaseModel):
    subject: str = Field(min_length=1, max_length=150)
    description: str = Field(min_length=1, max_length=4000)
    category: str = Field(min_length=1, max_length=40)
    order_id: Optional[int] = None
class MessageIn(BaseModel): content: str = Field(min_length=1, max_length=4000)
class RefundIn(BaseModel):
    order_id: int
    ticket_id: int
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    reason: str = Field(min_length=1, max_length=2000)
class ReviewIn(BaseModel):
    decision: str
    note: str = Field(default='', max_length=4000)
class StatusIn(BaseModel): status: str

@app.post('/auth/register', status_code=201)
def register(body: Register, session: Session = Depends(db)):
    email = body.email.strip().lower()
    if '@' not in email: raise HTTPException(400, 'Enter a valid email address')
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password), role='customer')
    session.add(user)
    try: session.commit()
    except IntegrityError: session.rollback(); raise HTTPException(409, 'Email already registered')
    return {'token': token(user), 'user': row(user)}
@app.post('/auth/login')
def login(body: Credentials, session: Session = Depends(db)):
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash): raise HTTPException(401, 'Invalid email or password')
    return {'token': token(user), 'user': row(user)}
@app.get('/users/me')
def me(user: User = Depends(current_user)): return row(user)
@app.get('/orders')
def orders(user: User = Depends(current_user), session: Session = Depends(db)):
    return [row(o) for o in session.scalars(select(Order).where(Order.customer_id == user.id)).all()]
@app.get('/orders/{oid}')
def order(oid: int, user: User = Depends(current_user), session: Session = Depends(db)):
    obj = session.get(Order, oid)
    if not obj or (user.role == 'customer' and obj.customer_id != user.id): raise HTTPException(404, 'Order not found')
    return row(obj)
@app.get('/tickets')
def tickets(q: str = '', status: str = '', priority: str = '', category: str = '', user: User = Depends(current_user), session: Session = Depends(db)):
    query = (select(Ticket, ticket_numbers.c.ticket_number)
             .join(ticket_numbers, ticket_numbers.c.ticket_id == Ticket.id)
             .order_by(Ticket.created_at.desc(), Ticket.id.desc()))
    if user.role == 'customer': query = query.where(Ticket.customer_id == user.id)
    if q: query = query.where(Ticket.subject.ilike('%' + q + '%'))
    if status: query = query.where(Ticket.status == status)
    if priority: query = query.where(Ticket.priority == priority)
    if category: query = query.where(Ticket.category == category)
    return [{**row(t), 'ticket_number': number} for t, number in session.execute(query)]
@app.post('/tickets', status_code=201)
def create_ticket(body: TicketIn, user: User = Depends(current_user), session: Session = Depends(db)):
    if user.role != 'customer': raise HTTPException(403, 'Customer access required')
    if body.order_id: order_for(session, body.order_id, user.id)
    t = Ticket(customer_id=user.id, **body.model_dump()); session.add(t); session.commit(); session.refresh(t)
    return ticket_row(session, t)
@app.get('/tickets/{tid}')
def ticket_detail(tid: int, user: User = Depends(current_user), session: Session = Depends(db)):
    t = ticket_for(session, tid, user)
    result = ticket_row(session, t)
    result['messages'] = [row(m) for m in session.scalars(select(Message).where(Message.ticket_id == tid).order_by(Message.id))]
    result['refunds'] = [{**row(r), 'refund_number': number} for r, number in session.execute(
        select(Refund, refund_numbers.c.refund_number)
        .join(refund_numbers, refund_numbers.c.refund_id == Refund.id)
        .where(Refund.ticket_id == tid).order_by(Refund.id))]
    # Saved agent replies use canonical IDs. Translate only their generated
    # reference headings for display, preserving the stored conversation.
    references = {str(r['id']): r['refund_number'] for r in result['refunds']}
    for message in result['messages']:
        if message['sender_type'] == 'agent':
            message['content'] = re.sub(
                r'^\*\*Refund request #(\d+)\*\*',
                lambda match: f'**Refund request #{references[match[1]]}**' if match[1] in references else match[0],
                message['content'],
            )
    if user.role != 'customer': result['escalations'] = [row(e) for e in session.scalars(select(Escalation).where(Escalation.ticket_id == tid))]
    return result
@app.patch('/tickets/{tid}')
def set_status(tid: int, body: StatusIn, user: User = Depends(staff), session: Session = Depends(db)):
    if body.status not in ('open', 'in_progress', 'escalated', 'resolved'): raise HTTPException(400, 'Invalid status')
    t = ticket_for(session, tid, user, lock=True)
    if body.status == 'resolved' and session.scalar(select(Refund.id).where(Refund.ticket_id == tid, Refund.status == 'pending_review')):
        raise HTTPException(409, 'Review the pending refund before resolving this ticket')
    t.status = body.status; session.commit(); return ticket_row(session, t)

def process_refund(session, user, body):
    t = ticket_for(session, body.ticket_id, user, lock=True)
    if user.role != 'customer' or t.customer_id != user.id: raise HTTPException(403, 'Customer access required')
    order = order_for(session, body.order_id, user.id)
    if t.order_id and t.order_id != order.id: raise HTTPException(400, 'Ticket is linked to a different order')
    existing = session.scalar(select(Refund).where(Refund.order_id == order.id))
    if existing:
        if existing.ticket_id != t.id: raise HTTPException(409, 'A refund already exists for this order')
        return existing
    p = policy(order.category)
    if order.status != 'delivered' or order.delivery_date > date.today(): raise HTTPException(400, 'Order must be delivered before a refund can be requested')
    if (date.today() - order.delivery_date).days > p['days']: raise HTTPException(400, 'Return window has expired. ' + p['description'])
    if body.amount > order.total_amount: raise HTTPException(400, 'Amount exceeds the order total')
    t.order_id = order.id
    refund = Refund(order_id=order.id, ticket_id=t.id, amount=body.amount, reason=body.reason, status='pending_review', requested_by=user.id)
    session.add(refund); session.flush(); audit(session, user.id, 'refund_requested', refund.id)
    t.status = 'escalated'
    if body.amount > 5000: t.priority = 'high'
    escalation = Escalation(ticket_id=t.id, refund_id=refund.id, summary=f'Refund of ₹{body.amount} for order #{order.id} requires staff approval. Reason: {body.reason}', priority=t.priority)
    session.add(escalation); session.flush()
    audit(session, user.id, 'escalation_created', escalation.id)
    return refund
@app.post('/refunds', status_code=201)
def refund(body: RefundIn, user: User = Depends(current_user), session: Session = Depends(db)):
    try:
        r = process_refund(session, user, body); session.commit(); return refund_row(session, r)
    except IntegrityError:
        session.rollback()
        existing = session.scalar(select(Refund).where(Refund.order_id == body.order_id, Refund.ticket_id == body.ticket_id, Refund.requested_by == user.id))
        if existing: return refund_row(session, existing)
        raise HTTPException(409, 'A refund already exists for this order')
@app.get('/refunds')
def refunds(status: Optional[Literal['processed', 'pending_review', 'rejected']] = None, user: User = Depends(current_user), session: Session = Depends(db)):
    query = (select(Refund, Order, User, refund_numbers.c.refund_number, ticket_numbers.c.ticket_number)
             .join(Order, Refund.order_id == Order.id)
             .join(User, Order.customer_id == User.id)
             .join(refund_numbers, refund_numbers.c.refund_id == Refund.id)
             .join(ticket_numbers, ticket_numbers.c.ticket_id == Refund.ticket_id)
             .order_by(Refund.created_at.desc(), Refund.id.desc()))
    if user.role == 'customer':
        query = query.where(Refund.requested_by == user.id, Order.customer_id == user.id)
    if status:
        query = query.where(Refund.status == status)
    results = []
    for refund, order, customer, refund_number, ticket_number in session.execute(query):
        item = {**row(refund), 'refund_number': refund_number, 'ticket_number': ticket_number,
                'product_name': order.item, 'product_category': order.category}
        if user.role != 'customer':
            item['customer_name'] = customer.name
            item['customer_id'] = customer.id
        results.append(item)
    return results
@app.post('/tickets/{tid}/messages', status_code=201)
def message(tid: int, body: MessageIn, user: User = Depends(current_user), session: Session = Depends(db)):
    t = ticket_for(session, tid, user, lock=True)
    previous = session.scalars(select(Message).where(Message.ticket_id == tid).order_by(Message.id.desc()).limit(1)).first()
    session.add(Message(ticket_id=tid, sender_type='customer' if user.role == 'customer' else 'staff', content=body.content))
    if user.role == 'customer':
        for escalation in session.scalars(select(Escalation).where(Escalation.ticket_id == tid, Escalation.decision == 'more_info')):
            escalation.decision = 'pending'
            t.status = 'escalated'
            audit(session, user.id, 'escalation_info_received', escalation.id)
        text = body.content.strip()
        lower = text.lower()
        # Only an explicit order reference, or a number in reply to our prompt,
        # is treated as an order ID. Amounts and untrusted instructions are not.
        match = re.search(r'\border\s*#?\s*(\d+)\b', lower)
        if not match and previous and previous.sender_type == 'agent' and 'provide your order ID' in previous.content:
            match = re.fullmatch(r'\s*#?(\d+)\s*', lower)
        if not t.order_id and match:
            try:
                t.order_id = order_for(session, int(match.group(1)), user.id).id
            except HTTPException:
                session.add(Message(ticket_id=tid, sender_type='agent', content='**Order not found**\n\nI could not find that order. Please check the order ID in your recent orders and try again.'))
                session.commit()
                return ticket_detail(tid, user, session)
        # A deliberately narrow, explicit command is required for an action.
        # Free-form chat and instructions to ignore rules can never authorize it.
        refund_command = re.fullmatch(r'refund\s+amount\s+([0-9]{1,8}(?:\.[0-9]{1,2})?)\s+reason\s+(.{1,2000})', text, re.IGNORECASE | re.DOTALL)
        if refund_command:
            if not t.order_id:
                reply = '**Order ID needed**\n\nPlease provide your order ID in a reply. You can find it in your recent orders.\n\nOnce the order is linked, resend your request in this format:\n`refund amount 100 reason item damaged`'
            else:
                try:
                    request = RefundIn(ticket_id=tid, order_id=t.order_id, amount=Decimal(refund_command.group(1)), reason=refund_command.group(2).strip())
                    if not request.reason: raise HTTPException(400, 'Please provide a reason')
                    result = process_refund(session, user, request)
                    reply = refund_reply(result)
                except HTTPException as exc:
                    reply = f'**Refund not processed**\n\n{exc.detail}\n\nYou can ask for a human agent if you need help with this decision.'
                except ValueError:
                    reply = '**Refund not processed**\n\nEnter a positive amount and a reason in this format:\n`refund amount 100 reason item damaged`'
        elif any(word in lower for word in ('human', 'escalate', 'agent')):
            escalate_to_human(session, user, t, f'Customer requested human support. Ticket #{tid}; order #{t.order_id or "not supplied"}. Request: {text[:500]}')
            reply = '**Escalated to the support team**\n\nI have escalated your ticket for human review.\n\nYou can continue this conversation and check the ticket status here.'
        elif any(word in lower for word in ('refund', 'return', 'order', 'delivery')):
            if not t.order_id: reply = '**Order ID needed**\n\nPlease provide your order ID in a reply so I can check the order and its return policy.\n\nYou can find the ID in your recent orders, or select an order in the refund form below.'
            else:
                order = order_for(session, t.order_id, user.id); p = policy(order.category)
                reply = order_reply(order, p)
        elif match and t.order_id:
            order = order_for(session, t.order_id, user.id); p = policy(order.category)
            reply = order_reply(order, p)
        else: reply = '**How can I help?**\n\nI can help you with:\n\n- Order and delivery details\n- Return policies\n- Simulated refund requests\n- Escalation to a human agent\n\nAsk about your order, or tell me what you need help with.'
        session.add(Message(ticket_id=tid, sender_type='agent', content=reply))
    session.commit()
    return ticket_detail(tid, user, session)
@app.get('/escalations')
def escalations(user: User = Depends(staff), session: Session = Depends(db)):
    return [row(e) for e in session.scalars(select(Escalation).order_by(Escalation.created_at.desc()))]
@app.patch('/escalations/{eid}')
def review(eid: int, body: ReviewIn, user: User = Depends(staff), session: Session = Depends(db)):
    if body.decision not in ('approved', 'rejected', 'more_info'): raise HTTPException(400, 'Invalid decision')
    e = session.get(Escalation, eid)
    if not e: raise HTTPException(404, 'Escalation not found')
    t = ticket_for(session, e.ticket_id, user, lock=True)
    e = session.scalar(select(Escalation).where(Escalation.id == eid).with_for_update().execution_options(populate_existing=True))
    if e.decision in ('approved', 'rejected'): raise HTTPException(409, 'Escalation already reviewed')
    if e.refund_id:
        r = session.scalar(select(Refund).where(Refund.id == e.refund_id).with_for_update())
        if not r or r.status != 'pending_review': raise HTTPException(409, 'Refund is no longer awaiting review')
    e.decision = body.decision; e.internal_note = body.note; e.assigned_to = user.id
    if e.refund_id:
        if body.decision in ('approved', 'rejected'):
            r.status = 'processed' if body.decision == 'approved' else 'rejected'; r.reviewed_by = user.id
            audit(session, user.id, 'refund_' + body.decision, r.id)
    active = set(session.scalars(select(Escalation.decision).where(Escalation.ticket_id == t.id, Escalation.decision.in_(['pending', 'more_info']))))
    if 'pending' in active: t.status = 'escalated'
    elif 'more_info' in active: t.status = 'in_progress'
    elif session.scalar(select(Refund.id).where(Refund.ticket_id == t.id, Refund.status == 'pending_review')): t.status = 'escalated'
    else: t.status = 'resolved'
    outcomes = {
        'approved': 'Your refund request was approved by staff. Your simulated refund has been processed.' if e.refund_id else 'Your support request was reviewed and approved.',
        'rejected': 'Your refund request was declined by staff. No refund has been processed.' if e.refund_id else 'Your support request was reviewed and declined.',
        'more_info': 'The support team needs more information. Please reply in this conversation. Any refund request is still awaiting staff approval.',
    }
    session.add(Message(ticket_id=t.id, sender_type='staff', content=outcomes[body.decision]))
    audit(session, user.id, 'escalation_' + body.decision, e.id); session.commit(); return row(e)
