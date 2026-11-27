import React from 'react';
import {formatTimestamp} from './chat-format.js';

export function WorkspaceTabs({activeTab, onChange, refundCount}) {
  function handleKey(event) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const target = event.key === 'Home' ? 'tickets' : event.key === 'End' ? 'refunds' : activeTab === 'tickets' ? 'refunds' : 'tickets';
    onChange(target);
    document.getElementById(`${target}-tab`)?.focus();
  }
  return <div className="workspace-tabs" role="tablist" aria-label="Support workspace">
    {['tickets', 'refunds'].map(tab => <button key={tab} id={`${tab}-tab`} role="tab" aria-selected={activeTab === tab} aria-controls={`${tab}-panel`} tabIndex={activeTab === tab ? 0 : -1} className={`workspace-tab ${activeTab === tab ? 'selected' : ''}`} onClick={() => onChange(tab)} onKeyDown={handleKey}>
      {tab === 'tickets' ? 'Tickets' : 'Refunds'}
      {tab === 'refunds' && <span className="tab-count">{refundCount}</span>}
    </button>)}
  </div>;
}

export function StaffTicketFilters({query, onQueryChange, filters, onChange, onClear, categories, visibleCount, totalCount}) {
  const active = Boolean(query || filters.status || filters.priority || filters.category);
  return <div className="ticket-filters">
    <input aria-label="Search ticket subjects" type="search" placeholder="Search subjects…" value={query} onChange={event => onQueryChange(event.target.value)}/>
    <div className="filter-grid">
      <label>Status<select value={filters.status} onChange={event => onChange({...filters, status: event.target.value})}>
        <option value="">All statuses</option>
        <option value="open">Open</option><option value="in_progress">In progress</option><option value="escalated">Escalated</option><option value="resolved">Resolved</option>
      </select></label>
      <label>Priority<select value={filters.priority} onChange={event => onChange({...filters, priority: event.target.value})}>
        <option value="">All priorities</option><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
      </select></label>
    </div>
    <label className="category-filter">Category<select value={filters.category} onChange={event => onChange({...filters, category: event.target.value})}>
      <option value="">All categories</option>{categories.map(category => <option key={category} value={category}>{category}</option>)}
    </select></label>
    <div className="filter-summary" aria-live="polite"><span>{visibleCount} of {totalCount} tickets</span>{active && <button type="button" className="link" onClick={onClear}>Clear filters</button>}</div>
  </div>;
}

const currency = new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR'});

export function RefundHistory({refunds, staff, busy, onOpenTicket}) {
  return <section id="refunds-panel" role="tabpanel" aria-labelledby="refunds-tab" className="panel refund-history">
    <div className="section-heading"><div><p className="eyebrow">{staff ? 'ALL CUSTOMERS' : 'YOUR REFUNDED PRODUCTS'}</p><h2>Completed refunds</h2></div><span className="count">{refunds.length}</span></div>
    <p className="muted refund-description">{staff ? 'Products with completed refunds across all customer accounts.' : 'Products you have received a completed refund for.'} All refunds are simulated.</p>
    {!refunds.length ? <div className="refund-empty"><span className="empty-icon" aria-hidden="true">↩</span><h3>{busy ? 'Loading refunds…' : 'No completed refunds yet'}</h3><p className="muted">{staff ? 'Completed customer refunds will appear here.' : 'Your refunded products will appear here once a refund is processed.'}</p></div> :
      <div className="refund-grid">{refunds.map(refund => <article className="refund-card" key={refund.id}>
        <div className="refund-card-top"><span className="refund-reference">REFUND #{refund.refund_number}</span><span className="pill green"><span className="status-dot" aria-hidden="true"/>Refunded</span></div>
        <h3>{refund.product_name}</h3>
        <p className="muted">Order #{refund.order_id} · {refund.product_category}</p>
        {staff && <p className="refund-customer">Customer: <strong>{refund.customer_name}</strong><span className="muted"> · #{refund.customer_id}</span></p>}
        <div className="refund-amount"><span className="muted">Amount refunded</span><strong>{currency.format(Number(refund.amount))}</strong></div>
        <p className="refund-reason"><span>Reason</span>{refund.reason}</p>
        <p className="refund-date">Requested {formatTimestamp(refund.created_at)}</p>
        <button className="secondary refund-ticket-link" onClick={() => onOpenTicket(refund.ticket_id)} disabled={busy}>View ticket #{refund.ticket_number}<span aria-hidden="true"> →</span></button>
      </article>)}</div>}
  </section>;
}
