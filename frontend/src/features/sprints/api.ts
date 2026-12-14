import { api } from '@/lib/api'
import type { Task } from '@/features/tasks/types'
import type { Paginated } from '@/types/api'
import type {
  CreateSprintInput,
  Sprint,
  SprintReportDefaults,
  SprintReportInput,
  SprintTasksAddResponse,
} from './types'

export const sprintKeys = {
  // ActiveSprintProgress ile aynı anahtar: sprinte görev eklenince ilerleme kartı da güncellenir
  list: (projectId: number) => ['tasks', 'sprints', projectId] as const,
  tasks: (sprintId: number) => ['tasks', 'sprint-tasks', sprintId] as const,
  backlog: (projectId: number) => ['tasks', 'backlog', projectId] as const,
}

// Sözleşme 11.1 – 11.3
export const sprintsApi = {
  list: (projectId: number) => api.get<Sprint[]>(`/projects/${projectId}/sprints`),
  create: (projectId: number, input: CreateSprintInput) => api.post<Sprint>(`/projects/${projectId}/sprints`, input),
  addTasks: (sprintId: number, taskIds: number[]) =>
    api.post<SprintTasksAddResponse>(`/sprints/${sprintId}/tasks`, { task_ids: taskIds }),
  removeTask: (sprintId: number, taskId: number) => api.delete<void>(`/sprints/${sprintId}/tasks/${taskId}`),
  tasksOf: (projectId: number, sprintId: number) =>
    api.get<Paginated<Task>>(`/projects/${projectId}/tasks?sprint_id=${sprintId}&page=1&limit=100`),
  // Backlog: tamamlanmamış ana görevler; sprinte atanmamış olanlar istemcide ayrılır
  // (sözleşmede "sprinti olmayan" filtresi yok)
  openTasks: (projectId: number) =>
    api.get<Paginated<Task>>(`/projects/${projectId}/tasks?status=TODO,IN_PROGRESS,REVIEW_TESTING&page=1&limit=100`),

  // Sözleşme 11.4: "Rapor bilgileri" penceresinin hazır değerleri (yalnızca proje yöneticisi)
  reportDefaults: (sprintId: number) => api.get<SprintReportDefaults>(`/sprints/${sprintId}/report/defaults`),

  // Sözleşme 11.5: Word raporunu üretip indirir. aiFilled false ise yapay zekâ bölümleri doldurulamamıştır
  // (X-Report-AI: false); rapor yine iner, kullanıcı uyarılır.
  createReport: async (sprintId: number, input: SprintReportInput) => {
    const headers = await api.download(`/sprints/${sprintId}/report`, `sprint_raporu_${sprintId}.docx`, {
      contentType: DOCX_MIME,
      extension: 'docx',
    }, { method: 'POST', body: input })
    return { aiFilled: headers.get('X-Report-AI')?.toLowerCase() !== 'false' }
  },
}

const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
