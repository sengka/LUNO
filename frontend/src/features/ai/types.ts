import type { StoryPoints, TaskPriority } from '@/features/tasks/types'

// Sözleşme 13.1: yanıtlarda hangi servisin kullanıldığı döner
export type LLMProvider = 'groq' | 'gemini'

export const PROVIDER_LABELS: Record<LLMProvider, string> = {
  groq: 'Groq',
  gemini: 'Gemini',
}

// Sözleşme 13.2: toplantı notundan çıkarılan görev önerileri
export interface ExtractedTask {
  title: string
  // Kişi projede bulunamazsa veya birden fazla eşleşme varsa null; kullanıcı seçer
  assignee_id: number | null
  assignee_name: string | null
  due_date: string | null
}

export interface ExtractTasksResponse {
  provider: LLMProvider
  suggestions: ExtractedTask[]
}

// Sözleşme 13.3
export interface SubtaskSuggestions {
  provider: LLMProvider
  suggestions: { title: string }[]
}

// Sözleşme 13.7: proje chatbotu
export interface ChatHistoryItem {
  role: 'user' | 'assistant'
  content: string
}

// Yalnızca yöneticiye döner; işlem yapılmaz, kullanıcı onaylarsa frontend 6.2'yi çağırır (FR-086)
export interface ProposedAction {
  type: 'CREATE_TASK'
  description: string
  endpoint: string
  payload: {
    title: string
    description?: string
    assignee_id?: number
    priority?: TaskPriority
    story_points?: StoryPoints
    due_date?: string
  }
}

export interface ChatResponse {
  provider: LLMProvider
  reply: string
  proposed_action: ProposedAction | null
}

// Sözleşme 13.4
export interface PointsSuggestion {
  provider: LLMProvider
  story_points: StoryPoints
  reason: string
}

// Sözleşme 13.5
export interface WeeklySummary {
  provider: LLMProvider
  from: string
  to: string
  summary: string
}

// Sözleşme 13.6
export interface CommentSummary {
  provider: LLMProvider
  decisions: string[]
  open_questions: string[]
  summary: string
}
