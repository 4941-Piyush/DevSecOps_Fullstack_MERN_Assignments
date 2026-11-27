import React, {useEffect, useRef, useState} from 'react';

const currency = new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR'});

export function CreateTicketForm({orders, busy, onSubmit}) {
  const [open, setOpen] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    data.order_id = data.order_id ? Number(data.order_id) : null;
    if (await onSubmit(data)) setOpen(false);
  }
  return <div className="customer-form-panel">
    <button type="button" className="form-toggle" aria-expanded={open} aria-controls="create-ticket-form" disabled={busy} onClick={() => setOpen(!open)}>Create a ticket</button>
    {open && <form id="create-ticket-form" onSubmit={submit} className="stack" autoComplete="off">
      <label>Subject<input name="subject" required maxLength="150" autoFocus/></label>
      <label>Category<select name="category"><option>Order issue</option><option>Refund</option><option>Delivery</option><option>Other</option></select></label>
      <label>Order (optional)<select name="order_id"><option value="">Select an order</option>{orders.map(order => <option key={order.id} value={order.id}>#{order.id} — {order.item}</option>)}</select></label>
      <label>Description<textarea name="description" required maxLength="4000"/></label>
      <div className="actions"><button disabled={busy}>Create ticket</button><button type="button" className="secondary" disabled={busy} onClick={() => setOpen(false)}>Cancel</button></div>
    </form>}
  </div>;
}

function RefundWarning({message, onClose}) {
  const dialog = useRef(null);
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog ref={dialog} className="refund-warning" aria-labelledby="refund-warning-title" aria-describedby="refund-warning-message" onClose={onClose}>
    <span className="warning-icon" aria-hidden="true">!</span>
    <h2 id="refund-warning-title">Refund amount too high</h2>
    <p id="refund-warning-message">{message}</p>
    <button type="button" autoFocus onClick={() => dialog.current.close()}>Edit amount</button>
  </dialog>;
}

function RefundForm({ticket, orders, busy, onSubmit, onCancel}) {
  const form = useRef(null);
  const amountInput = useRef(null);
  const [warning, setWarning] = useState('');
  function validateAmount() {
    const data = new FormData(form.current);
    const order = orders.find(order => order.id === Number(data.get('order_id')));
    const amount = Number(data.get('amount'));
    if (order && amount > Number(order.total_amount)) {
      setWarning(`The refund amount ${currency.format(amount)} exceeds the order price of ${currency.format(Number(order.total_amount))}. Enter an amount up to ${currency.format(Number(order.total_amount))}.`);
      return false;
    }
    return true;
  }
  async function submit(event) {
    event.preventDefault();
    if (!validateAmount()) return;
    const data = Object.fromEntries(new FormData(form.current));
    if (await onSubmit({order_id: Number(data.order_id), amount: Number(data.amount), reason: data.reason})) onCancel();
  }
  return <>
    <p className="muted refund-form-description">Every refund request requires staff approval. No refund is processed until staff approve it. Refunds are simulated.</p>
    <form ref={form} id="create-refund-form" onSubmit={submit} className="stack" autoComplete="off">
      <label>Order<select name="order_id" required defaultValue={ticket.order_id || ''} onChange={validateAmount}><option value="">Select an order</option>{orders.filter(order => !ticket.order_id || order.id === ticket.order_id).map(order => <option key={order.id} value={order.id}>#{order.id} — {order.item}</option>)}</select></label>
      <label>Amount (₹)<input ref={amountInput} name="amount" type="number" min="0.01" step="0.01" required onBlur={validateAmount}/></label>
      <label>Reason<textarea name="reason" required maxLength="2000"/></label>
      <div className="actions"><button disabled={busy}>Submit refund request</button><button type="button" className="secondary" disabled={busy} onClick={onCancel}>Cancel</button></div>
    </form>
    {warning && <RefundWarning message={warning} onClose={() => { setWarning(''); amountInput.current?.focus(); }}/>}
  </>;
}

export function RefundRequestForm({ticket, orders, busy, onSubmit}) {
  const [open, setOpen] = useState(false);
  const existing = ticket.refunds?.[0];
  if (existing) return <div className="customer-form-panel" role="status">
    <h3>{existing.status === 'pending_review' ? 'Awaiting staff approval' : existing.status === 'processed' ? 'Refund processed' : 'Refund request declined'}</h3>
    <p className="muted refund-form-description">{existing.status === 'pending_review'
      ? 'Your request has been submitted to the support team. No refund will be processed until staff approve it. You can add information in the conversation above.'
      : existing.status === 'processed' ? 'Your simulated refund has been processed. You can view it in the Refunds tab.'
      : 'The support team declined this request. You can ask for details in the conversation above.'}</p>
  </div>;
  return <div className="customer-form-panel">
    <button type="button" className="form-toggle" aria-expanded={open} aria-controls="create-refund-form" disabled={busy} onClick={() => setOpen(!open)}>Request a refund</button>
    {open && <RefundForm ticket={ticket} orders={orders} busy={busy} onSubmit={onSubmit} onCancel={() => setOpen(false)}/>}
  </div>;
}
