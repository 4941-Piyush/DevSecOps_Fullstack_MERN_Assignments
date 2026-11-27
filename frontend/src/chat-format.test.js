import assert from 'node:assert/strict';
import test from 'node:test';
import {parseTimestamp, formatTimestamp, normalizeAgentReply} from './chat-format.js';

test('PostgreSQL offsets, UTC and SQLite timestamps represent the same instant', () => {
  const expected = '2026-11-26T12:10:00.123Z';
  for (const value of [
    '2026-11-26T12:10:00.123456+00:00',
    '2026-11-26T12:10:00.123Z',
    '2026-11-26T12:10:00.123456',
    '2026-11-26 12:10:00.123456',
    '2026-11-26T17:40:00.123+05:30',
    '2026-11-26T17:40:00.123+0530',
  ]) {
    assert.equal(parseTimestamp(value)?.toISOString(), expected, value);
    assert.doesNotMatch(formatTimestamp(value), /invalid/i);
  }
});

test('missing or damaged timestamps have a safe and honest fallback', () => {
  for (const value of [null, undefined, '', 'broken', '2026-11-26T12:10:00+00:00Z']) {
    assert.equal(parseTimestamp(value), null);
    assert.equal(formatTimestamp(value), 'Time unavailable');
  }
});

test('old replies gain paragraph spacing and structured replies remain intact', () => {
  const legacy = 'Order #1: Headphones, delivered. To request a refund, use the form below. Requests over ₹5,000 require human review.';
  assert.match(normalizeAgentReply(legacy), /\n\nTo request/);
  assert.match(normalizeAgentReply(legacy), /\n\nRequests over/);
  const oldOrder = 'Order #1: Wireless headphones, delivered, delivered 2026-11-23, total ₹2499.00. Electronics may be returned within 30 days. Use the refund form below to submit a request.';
  assert.match(normalizeAgentReply(oldOrder), /\*\*Order #1\*\*/);
  assert.match(normalizeAgentReply(oldOrder), /- \*\*Item:\*\* Wireless headphones/);
  const structured = '**Order #1**\n\n- Item: Headphones\n- Status: delivered';
  assert.equal(normalizeAgentReply(structured), structured);
});
