export type DocumentProcessingStatus =
  | "uploaded"
  | "processing"
  | "completed"
  | "failed";

export interface DocumentItem {
  id: string;
  organization_id: string;
  owner_id: string;
  original_filename: string;
  file_extension: "pdf" | "txt";
  mime_type: string;
  file_size_bytes: number;
  file_hash: string;
  processing_status: DocumentProcessingStatus;
  processing_error_code: string | null;
  processing_error_message: string | null;
  page_count: number | null;
  chunk_count: number;
  embedding_model: string | null;
  created_at: string;
  updated_at: string;
  processing_started_at: string | null;
  processing_completed_at: string | null;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface DocumentUploadResponse {
  document: DocumentItem;
  is_duplicate: boolean;
  message: string;
}

export interface DocumentStatusResponse {
  id: string;
  processing_status: DocumentProcessingStatus;
  processing_error_code: string | null;
  processing_error_message: string | null;
  page_count: number | null;
  chunk_count: number;
  embedding_model: string | null;
  processing_started_at: string | null;
  processing_completed_at: string | null;
}
