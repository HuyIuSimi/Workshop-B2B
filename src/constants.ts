import type {Profile} from './types';

export const statuses: Record<string, string> = {
  NEW: 'Mới tiếp nhận',
  IN_PROGRESS: 'Đang xử lý',
  RESOLVED: 'Hoàn thành',
};

export const categories: Record<string, string> = {
  NETWORK: 'Mạng & Wi-Fi',
  COMPUTER: 'Máy tính',
  PRINTER: 'Máy in',
  SOFTWARE: 'Phần mềm',
  OTHER: 'Khác',
};

/** Allowed forward transitions; mirrors STATUS_FLOW in backend/app.py. */
export const NEXT_STATUS: Record<string, string> = {
  NEW: 'IN_PROGRESS',
  IN_PROGRESS: 'RESOLVED',
};

export const TICKET_PATH = /^\/tickets\/([a-f0-9]{32})$/;
export const PAGE_SIZE = '20';
export const TITLE_MAX = 160;
export const DESCRIPTION_MAX = 4000;
export const COMMENT_MAX = 2000;
export const NOTICE_MS = 5000;

const dateFormat = new Intl.DateTimeFormat('vi-VN', {dateStyle: 'medium', timeStyle: 'short'});

export const formatDate = (value: string) => dateFormat.format(new Date(value));

export const ticketCode = (ticketId: string) => 'SD-' + ticketId.slice(0, 8).toUpperCase();

export const isStaff = (profile: Profile) => profile.role === 'STAFF';

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : 'Có lỗi xảy ra. Vui lòng thử lại.';
