import { api } from '@/lib/api'
import type {
  ChatHistoryItem,
  ChatResponse,
  CommentSummary,
  ExtractTasksResponse,
  PointsSuggestion,
  SubtaskSuggestions,
  WeeklySummary,
} from './types'

// Sözleşme 13: LLM uç noktaları yalnızca öneri döndürür, hiçbir şey kaydetmez.
// Kullanıcı onaylarsa normal uç noktalar (ör. görev güncelleme) çağrılır.
export const aiApi = {
  chat: (projectId: number, message: string, history: ChatHistoryItem[]) =>
    api.post<ChatResponse>(`/ai/projects/${projectId}/chat`, { message, history }),
  extractTasks: (projectId: number, text: string) =>
    api.post<ExtractTasksResponse>(`/ai/projects/${projectId}/extract-tasks`, { text }),
  suggestSubtasks: (taskId: number) => api.post<SubtaskSuggestions>(`/ai/tasks/${taskId}/suggest-subtasks`),
  suggestPoints: (taskId: number) => api.post<PointsSuggestion>(`/ai/tasks/${taskId}/suggest-points`),
  weeklySummary: (projectId: number) => api.post<WeeklySummary>(`/ai/projects/${projectId}/weekly-summary`),
  summarizeComments: (taskId: number) => api.post<CommentSummary>(`/ai/tasks/${taskId}/summarize-comments`),
}
