import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import type { FormEvent } from 'react'

import { documentsApi } from '@/api/documents'
import type { DocumentKind, DocumentScope } from '@/api/documents'
import { Button, ErrorMessage, SectionHeading, Spinner, TextField } from '@/components/ui'
import { formatDate } from '@/lib/format'

interface Props {
  wallId: string
  scope: DocumentScope
  roomName?: string
}

const FIELD = 'rounded-xl border border-line-strong bg-surface px-3.5 py-2.5 text-base text-fg'

/** Shared document controls, displayed beside the location the file belongs to. */
export function DocumentsSection({ wallId, scope, roomName }: Props) {
  const [expanded, setExpanded] = useState(scope === 'wall')
  const [adding, setAdding] = useState(false)
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<DocumentKind>('invoice')
  const [date, setDate] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState('')
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)
  const panelId = useId()
  const queryClient = useQueryClient()
  const documents = useQuery({
    queryKey: ['documents', wallId, scope],
    queryFn: () => documentsApi.list(wallId, scope),
    enabled: expanded,
  })
  const upload = useMutation({
    mutationFn: (form: FormData) => documentsApi.upload(wallId, form),
    onSuccess: () => {
      setAdding(false)
      setTitle('')
      setDate('')
      setFile(null)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
  })
  const remove = useMutation({
    mutationFn: documentsApi.remove,
    onSuccess: () => {
      setConfirmDelete(null)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) {
      setFileError('Choose a file.')
      return
    }
    if (file.size > 4 * 1024 * 1024) {
      setFileError('Document must be 4 MB or smaller.')
      return
    }
    const form = new FormData()
    form.set('title', title.trim())
    form.set('kind', kind)
    form.set('document_date', date)
    form.set('scope', scope)
    form.set('file', file)
    upload.mutate(form)
  }

  return (
    <section className="my-6 rounded-2xl border border-line bg-surface p-4 sm:p-5">
      {scope === 'room' ? (
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls={panelId}
          onClick={() => setExpanded(!expanded)}
          className="flex w-full items-center justify-between gap-3 text-left text-sm font-semibold"
        >
          <span>Room invoices and inspections</span>
          <span aria-hidden="true">{expanded ? '▴' : '▾'}</span>
        </button>
      ) : <SectionHeading>Invoices and inspections</SectionHeading>}

      {expanded ? (
        <div id={panelId}>
          <p className="mt-2 text-sm text-fg-muted">
            {scope === 'room'
              ? `Documents for the whole ${roomName ?? 'room'}.`
              : 'Documents for this wall.'}
          </p>
          {documents.isPending ? <Spinner label="Loading documents" /> : null}
          {documents.isError ? (
            <div className="mt-3">
              <ErrorMessage error={documents.error} />
              <Button variant="secondary" size="sm" onClick={() => void documents.refetch()}>Retry</Button>
            </div>
          ) : null}
          {documents.isSuccess && documents.data.length === 0 ? (
            <p className="my-4 text-sm text-fg-faint">No invoices or inspection records added yet.</p>
          ) : null}
          {documents.data?.length ? (
            <ul className="my-4 divide-y divide-line">
              {documents.data.map((document) => (
                <li key={document.id} className="py-4 first:pt-0">
                  <p className="break-words font-semibold">{document.title}</p>
                  <p className="mt-1 text-sm text-fg-muted">
                    {document.kind === 'invoice' ? 'Invoice' : 'Inspection record'} · {formatDate(document.document_date)}
                  </p>
                  <p className="mt-1 break-all text-xs text-fg-faint">
                    {document.filename} · {Math.max(1, Math.ceil(document.size_bytes / 1024))} KB
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-4 text-sm font-semibold">
                    <a className="underline underline-offset-4" href={documentsApi.fileUrl(document.id)} target="_blank" rel="noopener noreferrer">Open file</a>
                    <a className="underline underline-offset-4" href={documentsApi.fileUrl(document.id, true)}>Download</a>
                    {document.can_delete ? (
                      <Button variant="ghost" size="sm" onClick={() => {
                        remove.reset()
                        setConfirmDelete(document.id)
                      }}>Delete</Button>
                    ) : null}
                  </div>
                  {confirmDelete === document.id ? (
                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      <p className="text-sm">Delete this document permanently?</p>
                      <Button variant="secondary" size="sm" disabled={remove.isPending} onClick={() => setConfirmDelete(null)}>Keep document</Button>
                      <Button variant="danger" size="sm" loading={remove.isPending} onClick={() => remove.mutate(document.id)}>Delete document</Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
          {remove.isError ? <ErrorMessage error={remove.error} /> : null}

          {adding ? (
            <form className="mt-4 grid gap-4 border-t border-line pt-4" onSubmit={submit}>
              <fieldset className="grid gap-4" disabled={upload.isPending}>
                <TextField label="Document title" value={title} onChange={(event) => setTitle(event.target.value)} required maxLength={160} />
                <label className="grid gap-1.5 text-sm font-medium">
                  Document type
                  <select className={FIELD} value={kind} onChange={(event) => setKind(event.target.value as DocumentKind)}>
                    <option value="invoice">Invoice</option>
                    <option value="inspection">Inspection record</option>
                  </select>
                </label>
                <TextField label={kind === 'invoice' ? 'Invoice date' : 'Inspection date'} type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
                <TextField
                  label="File"
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png"
                  required
                  hint="PDF, JPEG or PNG, up to 4 MB."
                  error={fileError}
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null)
                    setFileError('')
                    upload.reset()
                  }}
                />
              </fieldset>
              {upload.isError ? <ErrorMessage error={upload.error} /> : null}
              <div className="flex flex-wrap gap-3">
                <Button type="submit" loading={upload.isPending} disabled={!title.trim() || !date || !file}>Save document</Button>
                <Button variant="secondary" disabled={upload.isPending} onClick={() => {
                  setAdding(false)
                  upload.reset()
                  setFile(null)
                  setFileError('')
                }}>Cancel</Button>
              </div>
            </form>
          ) : (
            <Button variant="secondary" size="sm" onClick={() => setAdding(true)}>Add document</Button>
          )}
        </div>
      ) : null}
    </section>
  )
}
