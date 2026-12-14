import { useContext, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { BellIcon } from 'lucide-react'
import { api } from '@/lib/api'
import { AuthContext } from '@/features/auth/auth-context'
import { TimelineError } from '@/features/projects/TimelineFeedback'
import { TaskInsights } from '@/features/tasks/TaskInsights'
import type { Task } from '@/features/tasks/types'
import { statuses } from './report-statuses'

interface Dashboard {
  projects: { id: number; name: string; progress_percent: number; my_open_tasks: number }[]
  my_task_counts: Record<string, number>
  upcoming_tasks: Task[]
  unread_notification_count: number
}

// Görev durumlarının renkleri: Kanban sütunlarıyla aynı sırada
const STATUS_DOTS: Record<string, string> = {
  TODO: 'bg-[#8C7CF0]',
  IN_PROGRESS: 'bg-primary',
  REVIEW_TESTING: 'bg-[#E8A317]',
  DONE: 'bg-[#2FA463]',
}
const PROJECT_DOTS = ['#8C7CF0', '#F2A7C9', '#7FC8F8', '#F5B83D', '#3DDC97']

const longDate = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric', weekday: 'long' })
const dayFormat = new Intl.DateTimeFormat('tr-TR', { day: 'numeric' })
const monthFormat = new Intl.DateTimeFormat('tr-TR', { month: 'short' })

function DueDate({ value }: { value: string | null }) {
  if (!value) return <span className="w-12 text-center text-xs text-muted-foreground">Tarihsiz</span>
  const date = new Date(`${value}T00:00:00`)
  return (
    <time
      dateTime={value}
      className="flex w-12 shrink-0 flex-col items-center rounded-lg bg-secondary py-1 font-heading leading-tight text-brand"
    >
      <span className="text-base font-bold">{dayFormat.format(date)}</span>
      <span className="text-[10px] font-bold uppercase text-muted-foreground">{monthFormat.format(date)}</span>
    </time>
  )
}

// US-022 · Kontrol Paneli: görev sayıları, bugün yapılacaklar, yaklaşan teslimler ve projeler
export function HomePage() {
  const user = useContext(AuthContext)?.user
  const q = useQuery({ queryKey: ['tasks', 'dashboard'], queryFn: () => api.get<Dashboard>('/dashboard') })
  const firstName = user?.full_name.split(' ')[0]
  // Tarih sayfa açılırken bir kez hesaplanır
  const [today] = useState(() => longDate.format(new Date()))

  return (
    <div className="grid gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-bold text-muted-foreground">{today}</p>
          <h1 className="text-3xl font-bold text-brand">{firstName ? `Merhaba, ${firstName}` : 'Kontrol Paneli'}</h1>
        </div>
        {q.isSuccess && (
          <Link
            to="/bildirimler"
            className="flex items-center gap-2 rounded-xl bg-card px-4 py-2.5 text-sm font-bold text-brand shadow-sm hover:bg-secondary"
          >
            <BellIcon className="size-4" />
            <span>{q.data.unread_notification_count}</span>
            <span className="font-semibold text-muted-foreground">okunmamış bildirim</span>
          </Link>
        )}
      </header>

      {q.isPending && <p role="status">Özet yükleniyor…</p>}
      {q.isError && <TimelineError error={q.error} fetching={q.isFetching} retry={() => void q.refetch()} />}

      {q.isSuccess && (
        <section aria-label="Görevlerim" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {statuses.map(([key, label]) => (
            <div key={key} className="rounded-2xl bg-card p-5 shadow-sm">
              <h2 className="flex items-center gap-2 font-sans text-sm font-bold text-muted-foreground">
                <span className={`size-2 rounded-full ${STATUS_DOTS[key]}`} aria-hidden="true" />
                {label}
              </h2>
              <p className="mt-1 font-heading text-4xl font-bold text-brand">{q.data.my_task_counts[key]}</p>
            </div>
          ))}
        </section>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <TaskInsights />
        </div>

        {q.isSuccess && (
          <section className="grid gap-2 rounded-2xl bg-card p-5 shadow-sm lg:col-span-2">
            <h2 className="text-xl font-semibold text-brand">Yaklaşan teslimler</h2>
            {!q.data.upcoming_tasks.length && <p className="text-sm text-muted-foreground">Yaklaşan teslim bulunmuyor.</p>}
            <ul className="grid">
              {q.data.upcoming_tasks.map((t) => (
                <li key={t.id} className="border-b last:border-0">
                  <Link to={`/gorevler/${t.id}`} className="flex items-center gap-3 py-2.5 hover:text-brand">
                    <DueDate value={t.due_date} />
                    <span className="font-bold">{t.title}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      {q.isSuccess && (
        <section className="grid gap-4">
          <div className="flex items-baseline justify-between">
            <h2 className="text-xl font-semibold text-brand">Projelerim</h2>
            <Link to="/projeler" className="text-sm font-bold text-primary hover:text-brand">Tüm projeler</Link>
          </div>
          {!q.data.projects.length && <p className="text-muted-foreground">Henüz üyesi olduğun proje yok.</p>}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {q.data.projects.map((p, index) => (
              <Link
                key={p.id}
                to={`/projeler/${p.id}`}
                className="grid gap-3 rounded-2xl bg-card p-5 shadow-sm transition-shadow hover:shadow-md"
              >
                <h3 className="flex items-center gap-2.5 text-lg font-semibold text-brand">
                  <span className="size-3 rounded-[4px]" style={{ background: PROJECT_DOTS[index % PROJECT_DOTS.length] }} aria-hidden="true" />
                  {p.name}
                </h3>
                <div className="flex items-center gap-3">
                  <div
                    role="progressbar"
                    aria-label={`${p.name} ilerlemesi`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={p.progress_percent}
                    className="h-2 flex-1 overflow-hidden rounded-full bg-secondary"
                  >
                    <div className="h-full rounded-full bg-gradient-to-r from-primary to-[#C4A6F2]" style={{ width: `${p.progress_percent}%` }} />
                  </div>
                  <span className="text-sm font-bold">%{p.progress_percent.toLocaleString('tr-TR')}</span>
                </div>
                <p className="text-sm text-muted-foreground">{p.my_open_tasks} açık görevim</p>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
