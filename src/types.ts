export type Role = 'CUSTOMER' | 'STAFF';

export type Profile = {
  name: string;
  companyName: string;
  companyId: string;
  role: Role;
};

export type Ticket = {
  ticketId: string;
  title: string;
  description: string;
  category: string;
  status: string;
  version: number;
  companyName: string;
  createdByName: string;
  createdAt: string;
};

export type Entry = {
  createdAt: string;
  authorName: string;
  authorRole: string;
  type: string;
  message?: string;
  fromStatus?: string;
  toStatus?: string;
};

export type Detail = {
  ticket: Ticket;
  events: Entry[];
  cursor?: string;
};

export type TicketPage = {
  items: Ticket[];
  cursor: string | null;
};
