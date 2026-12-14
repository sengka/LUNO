import { WorkloadSummary } from './WorkloadSummary'
import { TaskInsights } from '@/features/tasks/TaskInsights'
import { ActiveSprintProgress } from './ActiveSprintProgress'
import { lazy, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import {
  CalendarIcon,
  ChartGanttIcon,
  InboxIcon,
  IterationCcwIcon,
  KanbanIcon,
  LightbulbIcon,
  PlusIcon,
  SettingsIcon,
  SparklesIcon,
  TrendingUpIcon,
} from 'lucide-react'
import { AccessDenied } from '@/components/AccessDenied'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { SprintPlanning } from '@/features/sprints/SprintPlanning'
import { TaskSearch } from '@/features/tasks/TaskSearch'
import { TaskCreateDialog } from '@/features/tasks/TaskCreateDialog'
import { TaskProposals } from '@/features/tasks/TaskProposals'
import { useProposals } from '@/features/tasks/use-proposals'
import { MeetingNotesTasks } from '@/features/ai/MeetingNotesTasks'
import { WorkloadBalance } from './WorkloadBalance'
import { projectDetailQuery } from './useIsProjectAdmin'
import { ApiError } from '@/lib/api'
import { ProjectEditForm } from './ProjectEditForm'
import { ProjectDeleteButton } from './ProjectDeleteButton'
import { ProjectMembers } from './ProjectMembers'
import { ProjectInvitePanel } from './ProjectInvitePanel'
import { ProjectWeeklySummary } from '@/features/ai/ProjectWeeklySummary'

const ProjectCalendar = lazy(() => import('./ProjectCalendar'))
const ProjectGantt = lazy(() => import('./ProjectGantt'))

function formatDate(value: string | null) {
  if (!value) return 'Belirtilmedi'

  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return 'Geçersiz tarih'

  return new Intl.DateTimeFormat('tr-TR', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(date)
}

// Yöneticiye sekmede onay bekleyen öneri sayısı
function PendingCount({ projectId }: { projectId: number }) {
  const proposals = useProposals(projectId)
  const count = proposals.data?.items.filter((task) => task.status === 'ONAY_BEKLIYOR').length ?? 0
  if (count === 0) return null
  return (
    <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground" aria-label={`${count} onay bekleyen öneri`}>
      {count}
    </span>
  )
}

function ProjectDetailContent() {
  const { projectId, view } = useParams()
  const id = Number(projectId)
  const validId = Number.isSafeInteger(id) && id > 0
  const [editing, setEditing] = useState(false)

  // useIsProjectAdmin ile aynı sorgu anahtarı: görev ve diğer bileşenler aynı isteği paylaşır
  const projectQuery = useQuery({
    ...projectDetailQuery(id),
    enabled: validId,
  })

  if (!validId) {
    return (
      <Alert variant="destructive" role="alert">
        <AlertDescription>Geçersiz proje numarası.</AlertDescription>
      </Alert>
    )
  }

  if (projectQuery.isPending) {
    return (
      <p role="status" className="text-muted-foreground">
        Proje bilgileri yükleniyor…
      </p>
    )
  }

  if (projectQuery.isError) {
    const error = projectQuery.error
    const status = error instanceof ApiError ? error.status : null

    // US-005: Üyesi olunmayan proje (403 PROJECT_ACCESS_DENIED)
    if (status === 403) {
      return (
        <AccessDenied
          title="Bu projeye erişimin yok"
          description="Bu projenin üyesi değilsin. Projeye eklenmek için proje yöneticine başvurabilirsin."
          backTo="/projeler"
          backLabel="Projelerime dön"
        />
      )
    }

    const message =
      status === 403
        ? 'Bu projeyi görüntüleme yetkin yok.'
        : status === 404
          ? 'Proje bulunamadı.'
          : error instanceof ApiError
            ? error.message
            : 'Proje bilgileri alınamadı.'

    return (
      <div className="grid gap-4">
        <Alert variant="destructive" role="alert">
          <AlertDescription>{message}</AlertDescription>
        </Alert>

        {status !== 403 && status !== 404 && (
          <Button
            variant="outline"
            className="justify-self-start"
            disabled={projectQuery.isFetching}
            onClick={() => void projectQuery.refetch()}
          >
            Tekrar dene
          </Button>
        )}
      </div>
    )
  }

  const project = projectQuery.data
  // #388: yetki sistem rolüne değil, giriş yapan kullanıcının bu projedeki rolüne bakar
  const isProjectAdmin = project.my_role === 'YONETICI'
  const knownViews = ['takvim', 'gantt', 'sprintler', 'oneriler', ...(isProjectAdmin ? ['is-yuku', 'yapay-zeka'] : [])]
  const activeView = view && knownViews.includes(view) ? view : 'kanban'
  const progress = Math.min(
    100,
    Math.max(0, project.progress_percent || 0),
  )

  return (
    <div className="grid gap-6">
      <header className="grid gap-5 rounded-xl border bg-card p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="mb-1 text-sm text-muted-foreground">
              Proje detayı
            </p>
            <h1 className="break-words text-2xl font-semibold">
              {project.name}
            </h1>
          </div>

          {isProjectAdmin && (
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => setEditing((current) => !current)}
                aria-expanded={editing}
                aria-controls="project-edit-panel"
              >
                <SettingsIcon className="size-4" />
                {editing ? 'Düzenlemeyi kapat' : 'Projeyi düzenle'}
              </Button>

              <ProjectDeleteButton project={project} />
            </div>
          )}
        </div>

        <div className="grid gap-2">
          <div className="flex justify-between gap-4 text-sm">
            <span className="text-muted-foreground">
              Genel ilerleme
            </span>
            <span className="font-medium">
              %{progress.toLocaleString('tr-TR', {
                maximumFractionDigits: 1,
              })}
            </span>
          </div>

          <div
            role="progressbar"
            aria-label="Proje ilerlemesi"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progress}
            className="h-2 overflow-hidden rounded-full bg-secondary"
          >
            <div
              className="h-full rounded-full bg-primary"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      </header>

      {isProjectAdmin && editing && (
        <section
          id="project-edit-panel"
          aria-label="Proje düzenleme"
          className="rounded-xl border bg-card p-5 sm:p-6"
        >
          <ProjectEditForm
            key={project.id}
            project={project}
            onClose={() => setEditing(false)}
          />
        </section>
      )}

      <section aria-labelledby="project-board-title" className="grid gap-5">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b">
          <h2 id="project-board-title" className="sr-only">Proje görünümleri</h2>
          <nav aria-label="Proje görünümleri" className="flex flex-wrap gap-4">
            {([
              ['kanban', 'Kanban', KanbanIcon, `/projeler/${project.id}`],
              ['takvim', 'Takvim', CalendarIcon, `/projeler/${project.id}/takvim`],
              ['gantt', 'Gantt', ChartGanttIcon, `/projeler/${project.id}/gantt`],
              // US-040: sprint planlama
              ['sprintler', 'Sprintler', IterationCcwIcon, `/projeler/${project.id}/sprintler`],
              // US-030 / US-031: görev önerileri
              ['oneriler', 'Öneriler', InboxIcon, `/projeler/${project.id}/oneriler`],
              // US-051: toplantı notundan görev (yalnızca proje yöneticisi, sözleşme 13.2)
              // US-050: iş yükü dağılımı ve devir önerileri (yalnızca proje yöneticisi, sözleşme 12.4)
              ...(isProjectAdmin ? [['is-yuku', 'İş yükü', TrendingUpIcon, `/projeler/${project.id}/is-yuku`] as const] : []),
              ...(isProjectAdmin ? [['yapay-zeka', 'Yapay zekâ', SparklesIcon, `/projeler/${project.id}/yapay-zeka`] as const] : []),
            ] as const).map(([value, label, Icon, to]) => <Link key={value} to={to} aria-current={activeView === value ? 'page' : undefined} className={`flex items-center gap-2 border-b-2 px-1 pb-3 font-semibold ${activeView === value ? 'border-primary text-brand' : 'border-transparent text-muted-foreground hover:text-brand'}`}><Icon className="size-4" />{label}{value === 'oneriler' && isProjectAdmin && <PendingCount projectId={project.id} />}</Link>)}
          </nav>
          {isProjectAdmin && activeView !== 'sprintler' && activeView !== 'yapay-zeka' && activeView !== 'is-yuku' && (
            <div className="pb-3">
              <TaskCreateDialog
                projectId={project.id}
                trigger={
                  <Button>
                    <PlusIcon />
                    Yeni görev
                  </Button>
                }
              />
            </div>
          )}
          {/* US-030: ekip üyesi görev önerir, yönetici onaylar */}
          {!isProjectAdmin && (
            <div className="pb-3">
              <TaskCreateDialog
                projectId={project.id}
                mode="propose"
                trigger={
                  <Button variant="outline">
                    <LightbulbIcon />
                    Görev öner
                  </Button>
                }
              />
            </div>
          )}
        </div>
        <Suspense fallback={<p role="status">Görünüm yükleniyor…</p>}>
          {activeView === 'takvim' ? <ProjectCalendar projectId={project.id} /> : activeView === 'gantt' ? <ProjectGantt projectId={project.id} /> : activeView === 'sprintler' ? <SprintPlanning projectId={project.id} /> : activeView === 'oneriler' ? <TaskProposals projectId={project.id} /> : activeView === 'yapay-zeka' ? <MeetingNotesTasks projectId={project.id} /> : activeView === 'is-yuku' ? <WorkloadBalance projectId={project.id} /> : <TaskSearch projectId={project.id} />}
        </Suspense>
      </section>

      <section
        aria-labelledby="project-info-title"
        className="grid gap-5 rounded-xl border bg-card p-5 sm:p-6"
      >
        <h2 id="project-info-title" className="text-lg font-semibold">
          Proje bilgileri
        </h2>

        <p className="whitespace-pre-wrap break-words text-sm text-muted-foreground">
          {project.description || 'Bu proje için açıklama eklenmemiş.'}
        </p>

        <dl className="grid gap-5 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-muted-foreground">Başlangıç tarihi</dt>
            <dd className="mt-1 font-medium">
              {formatDate(project.start_date)}
            </dd>
          </div>

          <div>
            <dt className="text-muted-foreground">Bitiş tarihi</dt>
            <dd className="mt-1 font-medium">
              {formatDate(project.end_date)}
            </dd>
          </div>

          <div>
            <dt className="text-muted-foreground">Ekip üyesi sayısı</dt>
            <dd className="mt-1 font-medium">{project.member_count}</dd>
          </div>

          <div>
            <dt className="text-muted-foreground">Oluşturan</dt>
            <dd className="mt-1 font-medium">
              {project.created_by?.full_name ?? 'Belirtilmedi'}
            </dd>
          </div>
        </dl>
      </section>

      <ActiveSprintProgress projectId={project.id} />
      <ProjectWeeklySummary projectId={project.id} />
      {isProjectAdmin && <Link to={`/projeler/${project.id}/raporlar`} className="text-brand underline">Proje raporları</Link>}
      <TaskInsights projectId={project.id} />
      {isProjectAdmin && <WorkloadSummary projectId={project.id} />}
      <ProjectMembers projectId={project.id} />
            {isProjectAdmin && <ProjectInvitePanel projectId={project.id} />}
    </div>
  )
}
export function ProjectDetailPage() {
  const { projectId } = useParams()

  return <ProjectDetailContent key={projectId} />
}
