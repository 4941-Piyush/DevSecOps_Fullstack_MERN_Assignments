import React from 'react';
import {formatTimestamp, normalizeAgentReply, parseTimestamp} from './chat-format.js';

function InlineText({text}) {
  // A small presentation-only subset: React escapes every text segment.
  // HTML, links and other executable markup are never interpreted.
  return text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={index}>{part.slice(1, -1)}</code>;
    return <React.Fragment key={index}>{part}</React.Fragment>;
  });
}

export function AgentReply({content}) {
  return <div className="agent-reply">{normalizeAgentReply(content).split(/\n\s*\n/).map((block, index) => {
    const lines = block.split('\n');
    if (lines.every(line => /^-\s/.test(line))) {
      return <ul key={index}>{lines.map((line, item) => <li key={item}><InlineText text={line.replace(/^-\s/, '')}/></li>)}</ul>;
    }
    return <p key={index}>{lines.map((line, item) => <React.Fragment key={item}>{item > 0 && <br/>}<InlineText text={line}/></React.Fragment>)}</p>;
  })}</div>;
}

export function ChatMessage({message}) {
  const isCustomer = message.sender_type === 'customer';
  const isAgent = message.sender_type === 'agent';
  const date = parseTimestamp(message.created_at);
  const sender = isAgent ? 'Support assistant' : isCustomer ? 'Customer' : 'Support team';
  return <article className={`message ${isCustomer ? 'mine' : ''}`}>
    <div className="message-meta">
      <span className="message-sender">{sender}</span>
      <span className="message-meta-dot" aria-hidden="true">·</span>
      {date ? <time dateTime={date.toISOString()} title={date.toLocaleString('en-IN', {timeZoneName: 'short'})}>{formatTimestamp(message.created_at)}</time> : <span>Time unavailable</span>}
    </div>
    {isAgent ? <AgentReply content={message.content}/> : <p className="message-text">{message.content}</p>}
  </article>;
}

export function StatusBadge({status}) {
  const labels = {open: 'Open', in_progress: 'In progress', escalated: 'Escalated', resolved: 'Resolved'};
  const label = labels[status] || String(status || 'Unknown').replaceAll('_', ' ');
  const variant = Object.hasOwn(labels, status) ? status : 'default';
  return <span className={`pill status-${variant}`} aria-label={`Ticket status: ${label}`}><span className="status-dot" aria-hidden="true"/>{label}</span>;
}
