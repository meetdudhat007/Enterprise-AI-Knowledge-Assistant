export type MessageRole = "user" | "assistant";

export type AnswerStatus =
  | "answered"
  | "insufficient_evidence"
  | "no_relevant_documents";

export interface CitationItem {
  citation_id: string;
  document_id: string;
  document_name: string;
  chunk_id: string;
  page_number: number | null;
  page_end: number | null;
  excerpt: string;
  similarity_score: number;
}

export interface ConversationSummary {
  id: string;
  organization_id: string;
  owner_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  answer_status: AnswerStatus | null;
  citations: CitationItem[];
  model_name: string | null;
  created_at: string;
}

export interface ConversationDetailResponse {
  conversation: ConversationSummary;
  messages: MessageItem[];
}

export interface AskQuestionPayload {
  question: string;
}

export interface AskQuestionResponse {
  conversation: ConversationSummary;
  user_message: MessageItem;
  assistant_message: MessageItem;
  citations: CitationItem[];
  answer_status: AnswerStatus;
  abstained: boolean;
}
