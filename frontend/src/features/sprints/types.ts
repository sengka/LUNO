// Sözleşme 2. bölüm: Sprint nesnesi
export interface Sprint {
  id: number
  project_id: number
  name: string
  goal: string | null
  start_date: string
  end_date: string
  capacity_points: number | null
  total_points: number
  done_points: number
  progress_percent: number
  is_active: boolean
}

// Sözleşme 11.3: görev eklenince kapasite aşıldıysa uyarı bayrağı da döner
export interface SprintTasksAddResponse extends Sprint {
  capacity_warning: boolean
}

export interface CreateSprintInput {
  name: string
  goal: string | null
  start_date: string
  end_date: string
  capacity_points: number | null
}

// Sözleşme 11.4 – 11.5: sprint raporu
export type SprintMeetingType = 'SPRINT_PLANNING' | 'SPRINT_REVIEW' | 'RETROSPECTIVE'

export interface SprintReportMeeting {
  type: SprintMeetingType
  date: string
  participant_ids: number[]
  notes: string
}

export interface SprintReportDefaults {
  prepared_by: { full_name: string; project_role: 'YONETICI' | 'EKIP_UYESI' }
  members: { id: number; full_name: string }[]
  meetings: SprintReportMeeting[]
  live_env_note: string
}

export interface SprintReportInput {
  meetings: SprintReportMeeting[]
  live_env_note: string
}
