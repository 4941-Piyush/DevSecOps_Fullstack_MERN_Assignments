"""Explicitly create local demonstration accounts and orders. Never use in production."""
from datetime import date, timedelta
from sqlalchemy import select
from main import SessionLocal, User, Order, hash_password

with SessionLocal() as session:
    for email, name, role in [('customer@example.com', 'Demo Customer', 'customer'), ('staff@example.com', 'Demo Support', 'staff')]:
        if not session.scalar(select(User).where(User.email == email)):
            session.add(User(email=email, name=name, role=role, password_hash=hash_password('DemoPass123!')))
    session.flush()
    customer = session.scalar(select(User).where(User.email == 'customer@example.com'))
    if not session.scalar(select(Order).where(Order.customer_id == customer.id)):
        session.add_all([
            Order(customer_id=customer.id, status='delivered', delivery_date=date.today()-timedelta(days=3), total_amount=2499, category='electronics', item='Wireless headphones'),
            Order(customer_id=customer.id, status='delivered', delivery_date=date.today()-timedelta(days=5), total_amount=7999, category='electronics', item='Smart watch'),
            Order(customer_id=customer.id, status='delivered', delivery_date=date.today()-timedelta(days=60), total_amount=1299, category='clothing', item='Cotton shirt'),
        ])
    session.commit()
print('Demo accounts and orders ready.')
