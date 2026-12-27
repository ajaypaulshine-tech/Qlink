import { useRef, useState, type DragEvent } from 'react';
import { Download, FileText, ImageIcon, Paperclip, Trash2, Upload, X } from 'lucide-react';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog';
import { useToast } from '@/components/feedback/ToastContext';
import { formatDateTime } from '@/utils/date';
import { cn } from '@/lib/utils';
import { ATTACHMENT_TYPES, validateAttachment } from '@/lib/validation';
import type { Attachment, AttachKind } from '@/types/accounts';
import { useAttachmentUrl, useAttachments, useRemoveAttachment, useUploadAttachment } from '../hooks/useAccounts';

const LABEL: Record<AttachKind, string> = { invoices: 'invoice', bills: 'bill', vouchers: 'voucher' };
const HINT = 'PDF, JPG, PNG or WebP, up to 300 KB each';
const isImage = (mime: string) => mime.startsWith('image/');

function download(url: string, name: string) {
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
}

function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** The files kept with a saved invoice, bill or voucher: thumbnails, a preview, download, add and remove. */
export function AttachmentsCard({ kind, docId, canManage }: { kind: AttachKind; docId: string; canManage: boolean }) {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const { data: files = [], isLoading } = useAttachments(kind, docId);
  const upload = useUploadAttachment();
  const remove = useRemoveAttachment();
  const [preview, setPreview] = useState<Attachment>();
  const [removing, setRemoving] = useState<Attachment>();

  async function add(list: File[]) {
    for (const file of list) {
      const problem = validateAttachment(file);
      if (problem) {
        toast.error('Not attached', problem);
        continue;
      }
      try {
        await upload.mutateAsync({ kind, docId, file });
        toast.success('File attached', file.name);
      } catch (err) {
        toast.error(`Could not attach ${file.name}`, err instanceof Error ? err.message : '');
      }
    }
  }

  const addButton = canManage && (
    <>
      <Button variant="outline" size="sm" leftIcon={<Upload className="h-4 w-4" />} loading={upload.isPending} onClick={() => inputRef.current?.click()}>
        Add files
      </Button>
      <input ref={inputRef} type="file" multiple accept={ATTACHMENT_TYPES.join(',')} className="hidden" aria-label="Choose files to attach"
        onChange={(e) => { const list = Array.from(e.target.files ?? []); e.target.value = ''; void add(list); }} />
    </>
  );

  return (
    <Card className="print:hidden">
      <CardHeader title="Attachments" subtitle={`Receipts, supplier invoices and photos kept with this ${LABEL[kind]}`} action={addButton || undefined} />
      <CardBody>
        {isLoading ? (
          <p className="text-sm text-surface-400">Loading files…</p>
        ) : files.length === 0 ? (
          <DropZone disabled={!canManage} onFiles={add}>
            <Paperclip className="mx-auto mb-2 h-6 w-6 text-surface-300" />
            <p className="text-sm text-surface-500">No files attached{canManage ? '. Drop files here or use Add files.' : '.'}</p>
            {canManage && <p className="mt-1 text-xs text-surface-400">{HINT}</p>}
          </DropZone>
        ) : (
          <DropZone disabled={!canManage} onFiles={add} bare>
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {files.map((f) => (
                <li key={f.id} className="group relative overflow-hidden rounded-lg border border-surface-200 bg-white dark:bg-surface-800">
                  <button type="button" onClick={() => setPreview(f)} className="block w-full text-left" aria-label={`Preview ${f.fileName}`}>
                    <Thumb kind={kind} docId={docId} file={f} />
                    <div className="border-t border-surface-100 px-2.5 py-2">
                      <p className="truncate text-xs font-medium text-surface-800" title={f.fileName}>{f.fileName}</p>
                      <p className="text-2xs text-surface-400">{fileSize(f.sizeBytes)}{f.createdAt ? ` · ${formatDateTime(f.createdAt)}` : ''}</p>
                    </div>
                  </button>
                  {canManage && (
                    <button type="button" onClick={() => setRemoving(f)} aria-label={`Remove ${f.fileName}`}
                      className="absolute right-1.5 top-1.5 rounded-md bg-white/90 p-1 text-surface-500 opacity-0 shadow-sm transition hover:text-danger-600 focus:opacity-100 group-hover:opacity-100 dark:bg-surface-900/90">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </DropZone>
        )}
      </CardBody>
      {preview && <PreviewDialog kind={kind} docId={docId} file={preview} onClose={() => setPreview(undefined)} />}
      <ConfirmDialog open={!!removing} onClose={() => setRemoving(undefined)} variant="danger" confirmLabel="Remove" loading={remove.isPending}
        title={`Remove ${removing?.fileName ?? 'file'}?`} description="The file is removed from this document. This cannot be undone."
        onConfirm={async () => {
          if (!removing) return;
          try {
            await remove.mutateAsync({ kind, docId, id: removing.id });
            toast.success('File removed', removing.fileName);
            setRemoving(undefined);
          } catch (err) {
            toast.error('Could not remove the file', err instanceof Error ? err.message : '');
          }
        }} />
    </Card>
  );
}

/** Accepts files dropped on it (when allowed); `bare` keeps the dashed frame off around a file grid. */
function DropZone({ disabled, onFiles, bare, children }: { disabled: boolean; onFiles: (files: File[]) => void; bare?: boolean; children: React.ReactNode }) {
  const [over, setOver] = useState(false);
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (!disabled) onFiles(Array.from(e.dataTransfer.files));
  };
  return (
    <div onDragOver={(e) => { if (!disabled) { e.preventDefault(); setOver(true); } }} onDragLeave={() => setOver(false)} onDrop={drop}
      className={cn(bare ? 'rounded-lg' : 'rounded-xl border-2 border-dashed border-surface-200 px-4 py-6 text-center', over && 'ring-2 ring-brand-400 bg-brand-50/40')}>
      {children}
    </div>
  );
}

function Thumb({ kind, docId, file }: { kind: AttachKind; docId: string; file: Attachment }) {
  const image = isImage(file.mimeType);
  const { url } = useAttachmentUrl(kind, docId, image ? file.id : undefined);
  return (
    <div className="grid h-24 place-items-center bg-surface-50 dark:bg-surface-900">
      {image && url ? (
        <img src={url} alt="" className="h-full w-full object-cover" />
      ) : image ? (
        <ImageIcon className="h-8 w-8 text-surface-300" />
      ) : (
        <div className="flex flex-col items-center gap-1 text-danger-500"><FileText className="h-8 w-8" /><span className="text-2xs font-semibold">PDF</span></div>
      )}
    </div>
  );
}

function PreviewDialog({ kind, docId, file, onClose }: { kind: AttachKind; docId: string; file: Attachment; onClose: () => void }) {
  const { url, isLoading, error } = useAttachmentUrl(kind, docId, file.id);
  return (
    <Dialog open onClose={onClose} title={file.fileName} description={`${fileSize(file.sizeBytes)}${file.createdBy ? ` · added by ${file.createdBy}` : ''}`} size="2xl"
      footer={<>
        <Button variant="outline" onClick={onClose}>Close</Button>
        {url && <Button leftIcon={<Download className="h-4 w-4" />} onClick={() => download(url, file.fileName)}>Download</Button>}
      </>}>
      <div className="grid min-h-[40vh] place-items-center rounded-lg bg-surface-50 dark:bg-surface-900">
        {error ? (
          <p className="text-sm text-danger-600">Could not open the file: {error.message}</p>
        ) : isLoading || !url ? (
          <p className="text-sm text-surface-400">Opening…</p>
        ) : isImage(file.mimeType) ? (
          <img src={url} alt={file.fileName} className="max-h-[70vh] max-w-full object-contain" />
        ) : (
          <iframe src={url} title={file.fileName} className="h-[70vh] w-full rounded-lg bg-white" />
        )}
      </div>
    </Dialog>
  );
}

/** Optional files on a new or edited document; they are uploaded once the document is saved. */
export function AttachmentPicker({ files, onChange }: { files: File[]; onChange: (files: File[]) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [errors, setErrors] = useState<string[]>([]);

  function add(list: File[]) {
    const problems = list.map(validateAttachment).filter((p): p is string => !!p);
    const ok = list.filter((f) => !validateAttachment(f));
    setErrors(problems);
    onChange([...files, ...ok].slice(0, 10));
  }

  return (
    <div>
      <p className="form-label">Attachments <span className="font-normal text-surface-400">(optional)</span></p>
      <DropZone disabled={false} onFiles={add}>
        <div className="flex flex-col items-center gap-2">
          <Button type="button" variant="outline" size="sm" leftIcon={<Paperclip className="h-4 w-4" />} onClick={() => inputRef.current?.click()}>Choose files</Button>
          <p className="text-xs text-surface-400">Or drop them here. {HINT}, up to 10 files.</p>
        </div>
        <input ref={inputRef} type="file" multiple accept={ATTACHMENT_TYPES.join(',')} className="hidden" aria-label="Choose files to attach"
          onChange={(e) => { const list = Array.from(e.target.files ?? []); e.target.value = ''; add(list); }} />
      </DropZone>
      {files.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="flex items-center gap-1.5 rounded-full bg-surface-100 py-1 pl-3 pr-1.5 text-xs text-surface-700 dark:bg-surface-800">
              {isImage(f.type) ? <ImageIcon className="h-3.5 w-3.5" /> : <FileText className="h-3.5 w-3.5" />}
              <span className="max-w-[200px] truncate">{f.name}</span>
              <span className="text-surface-400">{fileSize(f.size)}</span>
              <button type="button" onClick={() => onChange(files.filter((_, j) => j !== i))} aria-label={`Remove ${f.name}`} className="rounded-full p-0.5 hover:bg-surface-200">
                <X className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {errors.map((e) => <p key={e} className="form-error mt-1" role="alert">{e}</p>)}
    </div>
  );
}
