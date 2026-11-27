const timestampFormat = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric',
  hour: '2-digit', minute: '2-digit', hour12: true,
});

export function parseTimestamp(value) {
  if (typeof value !== 'string' || !value.trim()) return null;
  let normalized = value.trim().replace(' ', 'T');
  // SQLite returns UTC timestamps without an offset; PostgreSQL includes one.
  // Only add UTC when there is no timezone already present.
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(normalized)) return null;
  normalized = normalized.replace(/(\.\d{3})\d+/, '$1');
  if (!/(?:Z|[+-]\d{2}:?\d{2})$/i.test(normalized)) normalized += 'Z';
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatTimestamp(value) {
  const date = parseTimestamp(value);
  return date ? timestampFormat.format(date) : 'Time unavailable';
}

// Preserve useful paragraph breaks in replies saved by the earlier agent.
export function normalizeAgentReply(content) {
  const text = String(content ?? '');
  if (text.includes('\n') || !/^Order #\d+:/.test(text)) return text;
  const legacyOrder = text.match(/^Order #(\d+): (.+), ([\w ]+), delivered (\d{4}-\d{2}-\d{2}), total ₹([\d,.]+)\. ([\s\S]+)$/);
  const formatted = legacyOrder
    ? `**Order #${legacyOrder[1]}**\n\n- **Item:** ${legacyOrder[2]}\n- **Status:** ${legacyOrder[3]}\n- **Delivery date:** ${legacyOrder[4]}\n- **Order total:** ₹${legacyOrder[5]}\n\n${legacyOrder[6]}`
    : text;
  return formatted
    .replace(/\. (To request a refund,|Use the refund form)/, '\n\n$1')
    .replace(/\. (Requests over ₹)/, '\n\n$1');
}
