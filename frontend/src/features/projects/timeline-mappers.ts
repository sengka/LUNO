import type { CalendarEvent, GanttItem } from './timeline-types'

const STATUS_COLORS = {
  TODO: '#64748b', IN_PROGRESS: '#b45309', REVIEW_TESTING: '#7c3aed', DONE: '#047857',
}

// Date-only arithmetic avoids daylight-saving and UTC/local conversion shifts.
export function addDays(value: string, days: number) {
  const date = new Date(`${value}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function toCalendarEvent(event: CalendarEvent) {
  const start = event.start_date ?? event.due_date
  if (!start) return null
  return {
    id: String(event.task_id),
    title: event.title,
    start,
    end: addDays(event.due_date ?? start, 1),
    allDay: true,
    url: `/gorevler/${event.task_id}`,
    className: `task-${event.status.toLowerCase()}`,
    color: STATUS_COLORS[event.status],
    contrastColor: '#ffffff',
    extendedProps: { status: event.status, assignee: event.assignee },
  }
}

export function visibleGanttItems(items: GanttItem[]) {
  const validDate = (value: string) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(`${value}T00:00:00Z`)) && new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) === value
  return items.filter(item => validDate(item.start_date) && validDate(item.due_date) && item.start_date <= item.due_date)
}

export function toGanttTask(item: GanttItem, visibleIds?: ReadonlySet<number>) {
  return {
    id: String(item.task_id),
    name: item.title,
    start: item.start_date,
    end: item.due_date,
    progress: item.progress_percent,
    custom_class: `task-${item.status.toLowerCase()}`,
    // Frappe dependencies are predecessors: B in A.depends_on draws B → A.
    dependencies: [...new Set(item.depends_on ?? [])].filter(id => id !== item.task_id && (!visibleIds || visibleIds.has(id))).map(String),
  }
}
