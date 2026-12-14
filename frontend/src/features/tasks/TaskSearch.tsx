import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { api } from '@/lib/api'
import type { Paginated } from '@/types/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { membersApi } from '@/features/projects/members-api'
import { TimelineError } from '@/features/projects/TimelineFeedback'
import { tasksApi, taskKeys } from './api'
import { KanbanBoard } from './KanbanBoard'
import { TaskCard } from './TaskCard'
import { PRIORITY_LABELS, type Task } from './types'

const emptyFilters = { assignee_id: '', status: '', priority: '', label_id: '', sprint_id: '' }
const statusLabels = { TODO: 'Yapılacak', IN_PROGRESS: 'Devam ediyor', REVIEW_TESTING: 'İnceleme ve test', DONE: 'Tamamlandı', ONAY_BEKLIYOR: 'Onay bekliyor', REDDEDILDI: 'Reddedildi' }

export function TaskSearch({ projectId }: { projectId: number }) {
  const [url, setUrl] = useSearchParams()
  const [search, setSearch] = useState(() => url.get('search') ?? '')
  const [debounced, setDebounced] = useState(() => search.trim())
  const [{ filters, page }, setSelection] = useState(() => ({
    filters: Object.fromEntries(Object.keys(emptyFilters).map(key => [key, url.get(key) ?? ''])) as typeof emptyFilters,
    page: Math.max(1, Number.isSafeInteger(Number(url.get('page'))) ? Number(url.get('page')) : 1),
  }))
  useEffect(() => {
    const next = new URLSearchParams()
    if (search.trim()) next.set('search', search.trim())
    Object.entries(filters).forEach(([key, value]) => { if (value) next.set(key, value) })
    if (page > 1) next.set('page', String(page))
    if (next.toString() !== url.toString()) setUrl(next, { replace: true })
  }, [search, filters, page, url, setUrl])
  useEffect(() => {
    if (search.trim() === debounced) return
    const timer = setTimeout(() => {
      setDebounced(search.trim())
      setSelection(value => ({ ...value, page: 1 }))
    }, 300)
    return () => clearTimeout(timer)
  }, [search, debounced])
  const active = Boolean(search.trim() || Object.values(filters).some(Boolean))
  const waiting = search.trim() !== debounced
  const members = useQuery({ queryKey: ['projects', projectId, 'members'], queryFn: () => membersApi.list(projectId) })
  const labels = useQuery({ queryKey: taskKeys.labels(projectId), queryFn: () => tasksApi.listLabels(projectId) })
  const sprints = useQuery({ queryKey: ['tasks', 'sprints', projectId], queryFn: () => api.get<{ id: number; name: string }[]>(`/projects/${projectId}/sprints`) })
  const params = new URLSearchParams({ page: String(page), limit: '12' })
  if (debounced) params.set('search', debounced)
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value) })
  const query = useQuery({
    queryKey: ['tasks', 'search', projectId, filters, debounced, page],
    queryFn: ({ signal }) => api.get<Paginated<Task>>(`/projects/${projectId}/tasks?${params}`, { signal }),
    enabled: active && !waiting,
    retry: false,
  })
  const change = (key: keyof typeof filters, value: string) => setSelection(current => ({ filters: { ...current.filters, [key]: value }, page: 1 }))
  const clear = () => { setSearch(''); setDebounced(''); setSelection({ filters: emptyFilters, page: 1 }) }
  const selectClass = 'mt-1 w-full rounded-md border bg-background p-2 text-sm'
  return <div className="grid gap-5">
    <section aria-labelledby="task-search-title" className="grid gap-4 rounded-2xl bg-card shadow-sm p-4">
      <h3 id="task-search-title" className="font-semibold text-brand">Görev arama ve filtreleme</h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="text-sm">Görev adı<Input className="mt-1" type="search" value={search} placeholder="Görev adında ara…" onChange={event => setSearch(event.target.value)} /></label>
        <label className="text-sm">Kişi<select className={selectClass} value={filters.assignee_id} onChange={event => change('assignee_id', event.target.value)} disabled={members.isPending || members.isError}><option value="">Tüm kişiler</option>{members.data?.map(member => <option key={member.user.id} value={member.user.id}>{member.user.full_name}</option>)}</select></label>
        <label className="text-sm">Durum<select className={selectClass} value={filters.status} onChange={event => change('status', event.target.value)}><option value="">Tüm durumlar</option>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="text-sm">Öncelik<select className={selectClass} value={filters.priority} onChange={event => change('priority', event.target.value)}><option value="">Tüm öncelikler</option>{Object.entries(PRIORITY_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="text-sm">Etiket<select className={selectClass} value={filters.label_id} onChange={event => change('label_id', event.target.value)} disabled={labels.isPending || labels.isError}><option value="">Tüm etiketler</option>{labels.data?.map(label => <option key={label.id} value={label.id}>{label.name}</option>)}</select></label>
        <label className="text-sm">Sprint<select className={selectClass} value={filters.sprint_id} onChange={event => change('sprint_id', event.target.value)} disabled={sprints.isPending || sprints.isError}><option value="">Tüm sprintler</option>{sprints.data?.map(sprint => <option key={sprint.id} value={sprint.id}>{sprint.name}</option>)}</select></label>
      </div>
      {[members, labels, sprints].map((result, index) => result.isError && <TimelineError key={index} error={result.error} fetching={result.isFetching} retry={() => void result.refetch()} />)}
      <Button className="justify-self-start" variant="outline" disabled={!active} onClick={clear}>Filtreleri temizle</Button>
    </section>
    {!active ? <KanbanBoard projectId={projectId} /> : <section aria-label="Görev arama sonuçları" aria-busy={query.isFetching || waiting} className="grid gap-4">
      <p className="text-sm text-muted-foreground">Kanban panosunda sürükleyerek taşımak için filtreleri temizle. Görev ayrıntılarını sonuç kartından açabilirsin.</p>
      {(waiting || query.isPending || query.isFetching) && <p role="status">Görevler aranıyor…</p>}
      {!waiting && query.isError && <TimelineError error={query.error} fetching={query.isFetching} retry={() => void query.refetch()} />}
      {!waiting && !query.isFetching && query.isSuccess && <>
        <p role="status">{query.data.total} görev bulundu</p>
        {!query.data.items.length && <p className="rounded-xl border border-dashed p-6">Eşleşen görev yok. Arama terimini değiştir veya filtreleri temizle.</p>}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{query.data.items.map(task => <TaskCard key={task.id} task={task} />)}</div>
        {query.data.total > query.data.limit && <nav aria-label="Arama sonuç sayfaları" className="flex flex-wrap items-center gap-3">
          <Button variant="outline" disabled={page === 1} onClick={() => setSelection(value => ({ ...value, page: page - 1 }))}>Önceki</Button>
          <span>Sayfa {page} / {Math.ceil(query.data.total / query.data.limit)}</span>
          <Button variant="outline" disabled={page * query.data.limit >= query.data.total} onClick={() => setSelection(value => ({ ...value, page: page + 1 }))}>Sonraki</Button>
        </nav>}
      </>}
    </section>}
  </div>
}
