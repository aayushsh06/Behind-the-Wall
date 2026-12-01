import { apiUrl, http } from '@/api/client'

export type DocumentScope = 'wall' | 'room'
export type DocumentKind = 'invoice' | 'inspection'

export interface AttachedDocument {
  id: string
  kind: DocumentKind
  title: string
  document_date: string
  filename: string
  content_type: string
  size_bytes: number
  created_at: string
  can_delete: boolean
}

export const documentsApi = {
  list: (wallId: string, scope: DocumentScope) =>
    http.get<AttachedDocument[]>(`/walls/${wallId}/documents?scope=${scope}`),
  upload: (wallId: string, form: FormData) =>
    http.postForm<AttachedDocument>(`/walls/${wallId}/documents`, form),
  remove: (id: string) => http.delete(`/documents/${id}`),
  fileUrl: (id: string, download = false) =>
    apiUrl(`/documents/${id}/file${download ? '?download=true' : ''}`),
}
