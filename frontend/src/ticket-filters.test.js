import assert from 'node:assert/strict';
import test from 'node:test';
import {filterTickets, emptyTicketFilters} from './ticket-filters.js';

const tickets = [
  {id: 1, subject: 'Refund for headphones', status: 'resolved', priority: 'high', category: 'Refund'},
  {id: 2, subject: 'Delivery issue', status: 'open', priority: 'normal', category: 'Delivery'},
  {id: 3, subject: 'Refund for watch', status: 'escalated', priority: 'high', category: 'Refund'},
];

test('ticket search combines status, priority and category filters', () => {
  assert.deepEqual(filterTickets(tickets, {query: ' REFUND ', priority: 'high', category: 'Refund'}).map(ticket => ticket.id), [1, 3]);
  assert.deepEqual(filterTickets(tickets, {query: 'refund', status: 'resolved', priority: 'high', category: 'Refund'}).map(ticket => ticket.id), [1]);
  assert.deepEqual(filterTickets(tickets, {status: 'open', priority: 'high'}), []);
});

test('clearing filters restores all tickets without changing the source list', () => {
  const original = JSON.stringify(tickets);
  assert.equal(filterTickets(tickets, {query: '', ...emptyTicketFilters}).length, 3);
  filterTickets(tickets, {status: 'resolved'});
  assert.equal(JSON.stringify(tickets), original);
});
