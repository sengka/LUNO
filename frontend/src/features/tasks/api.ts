import { api } from '@/lib/api'
import type { Paginated } from '@/types/api'

import type {
  ActiveTaskStatus,
  BoardResponse,
  CreateLabelInput,
  CreateSubtaskInput,
  CreateTaskInput,
  Label,
  StoryPoints,
  Task,
  TaskPriority,
  UpdateTaskInput,
} from './types'


// Sözleşme 6.8: yalnızca gönderilen alanlar onaylanırken göreve işlenir
export interface ApproveTaskInput {
  title?: string
  priority?: TaskPriority
  story_points?: StoryPoints
}

export const taskKeys = {
  all: ['tasks'] as const,
  detail: (id: number) => ['tasks', 'detail', id] as const,
  subtasks: (id: number, page: number) => ['tasks', 'subtasks', id, page] as const,
  labels: (projectId: number) => ['projects', 'labels', projectId] as const,

  board: (projectId: number) => ['tasks', 'board', projectId] as const,
  // US-030 / US-031: onay bekleyen ve reddedilen öneriler
  proposals: (projectId: number) => ['tasks', 'proposals', projectId] as const,
}

export const tasksApi = {
  addDependency: (taskId: number, dependsOnId: number) => api.post<Task>(`/tasks/${taskId}/dependencies`, { depends_on_id: dependsOnId }),
  removeDependency: (taskId: number, dependsOnId: number) => api.delete<void>(`/tasks/${taskId}/dependencies/${dependsOnId}`),
  dependencyCandidates: (projectId: number, search: string, parentId: number | null, page: number, signal?: AbortSignal) => {
    const params = new URLSearchParams({ page: String(page), limit: '10', include_pending: 'true' })
    if (search) params.set('search', search)
    if (parentId !== null) params.set('parent_id', String(parentId))
    return api.get<Paginated<Task>>(`/projects/${projectId}/tasks?${params}`, { signal })
  },
  create: (projectId: number, input: CreateTaskInput) => api.post<Task>(`/projects/${projectId}/tasks`, input),
  board: (projectId: number) => api.get<BoardResponse>(`/projects/${projectId}/board`),
  // Sözleşme 6.5: position verilirse kart hedef sütunda o sıraya yerleşir (0 = en üst)
  updateStatus: (id: number, status: ActiveTaskStatus, position?: number) =>
    api.patch<Task>(`/tasks/${id}/status`, position === undefined ? { status } : { status, position }),
  // Sözleşme 6.6: kapasite aşımında 409 döner; "Yine de ata" için confirmOverCapacity: true
  updateAssignee: (id: number, assigneeId: number | null, confirmOverCapacity = false) =>
    api.patch<Task>(`/tasks/${id}/assignee`, { assignee_id: assigneeId, confirm_over_capacity: confirmOverCapacity }),

  getDetail: (id: number) => api.get<Task>(`/tasks/${id}`),
  update: (id: number, input: UpdateTaskInput) => api.patch<Task>(`/tasks/${id}`, input),
  remove: (id: number) => api.delete<void>(`/tasks/${id}`),
  listSubtasks: (projectId: number, parentId: number, page: number) =>
    api.get<Paginated<Task>>(`/projects/${projectId}/tasks?parent_id=${parentId}&include_pending=true&page=${page}&limit=10`),
  createSubtask: (parentId: number, input: CreateSubtaskInput) =>
    api.post<Task>(`/tasks/${parentId}/subtasks`, input),
  listLabels: (projectId: number) => api.get<Label[]>(`/projects/${projectId}/labels`),
  createLabel: (projectId: number, input: CreateLabelInput) =>
    api.post<Label>(`/projects/${projectId}/labels`, input),

  // Sözleşme 6.1: status açıkça verilince include_pending gerekmez
  listProposals: (projectId: number) =>
    api.get<Paginated<Task>>(`/projects/${projectId}/tasks?status=ONAY_BEKLIYOR,REDDEDILDI&limit=100`),
  // Sözleşme 6.8 / 6.9 (yalnızca yönetici)
  approve: (id: number, changes?: ApproveTaskInput) => api.post<Task>(`/tasks/${id}/approve`, changes ?? {}),
  reject: (id: number, reason: string | null) =>
    api.post<Task>(`/tasks/${id}/reject`, reason ? { reason } : {}),
}
