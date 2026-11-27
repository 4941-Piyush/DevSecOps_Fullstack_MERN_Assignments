"""One-time correction of simulated refunds processed by the former automatic rule."""
from sqlalchemy import select
from main import SessionLocal, Refund, Escalation, Message, Ticket, audit


def requeue_auto_refunds(session):
    corrected = []
    for refund in session.scalars(select(Refund).where(Refund.status == 'processed', Refund.reviewed_by.is_(None)).with_for_update()):
        review = session.scalar(select(Escalation).where(Escalation.refund_id == refund.id))
        # Preserve any recorded final staff decision.
        if review and review.decision in ('approved', 'rejected'):
            continue
        ticket = session.get(Ticket, refund.ticket_id)
        refund.status = 'pending_review'
        ticket.status = 'escalated'
        if refund.amount > 5000: ticket.priority = 'high'
        if review:
            review.decision = 'pending'
        else:
            session.add(Escalation(ticket_id=ticket.id, refund_id=refund.id,
                                   summary=f'Refund for order #{refund.order_id} requires staff approval. Reason: {refund.reason}',
                                   priority=ticket.priority))
        session.add(Message(ticket_id=ticket.id, sender_type='agent', content='**Refund awaiting staff approval**\n\nYour refund request is now awaiting staff review. It will only be processed after staff approve it. This is a simulation; no money has been transferred.'))
        audit(session, refund.requested_by, 'refund_review_required', refund.id)
        corrected.append(refund.id)
    return corrected


if __name__ == '__main__':
    with SessionLocal.begin() as session:
        corrected = requeue_auto_refunds(session)
    print({'refunds_returned_to_staff_review': corrected})
