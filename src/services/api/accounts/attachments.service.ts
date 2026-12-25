import { apiClient } from '@/lib/axios';
import type { Attachment, AttachKind } from '@/types/accounts';
import { del, get } from '../http';
import { nullToUndefined, unwrap } from './convert';

/** Files attached to invoices, bills and vouchers. The server keeps them in the database. */

const path = (kind: AttachKind, docId: string) => `/accounts/attachments/${kind}/${docId}`;

export const attachmentService = {
  async list(kind: AttachKind, docId: string): Promise<Attachment[]> {
    return unwrap(await get<Attachment[]>(path(kind, docId))).map(nullToUndefined);
  },

  async upload(kind: AttachKind, docId: string, file: File): Promise<Attachment> {
    const body = new FormData();
    body.append('file', file);
    const { data } = await apiClient.post<Attachment>(path(kind, docId), body, { headers: { 'Content-Type': 'multipart/form-data' } });
    return nullToUndefined(data);
  },

  /** The file itself, fetched with the sign-in token, for a preview or a download. */
  async blob(kind: AttachKind, docId: string, id: string): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(`${path(kind, docId)}/${id}`, { responseType: 'blob' });
    return data;
  },

  async remove(kind: AttachKind, docId: string, id: string): Promise<void> {
    await del(`${path(kind, docId)}/${id}`);
  },
};
