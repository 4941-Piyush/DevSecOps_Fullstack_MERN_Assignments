export const emptyTicketFilters = {status: '', priority: '', category: ''};

export function filterTickets(tickets, {query = '', status = '', priority = '', category = ''} = {}) {
  const search = query.trim().toLowerCase();
  return tickets.filter(ticket =>
    (!search || ticket.subject.toLowerCase().includes(search)) &&
    (!status || ticket.status === status) &&
    (!priority || ticket.priority === priority) &&
    (!category || ticket.category === category)
  );
}
