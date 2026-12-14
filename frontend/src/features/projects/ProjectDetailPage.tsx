import { WorkloadSummary } from './WorkloadSummary'
import { TaskInsights } from '@/features/tasks/TaskInsights'
import { ActiveSprintProgress } from './ActiveSprintProgress'
import { lazy, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart3Icon,
  CalendarIcon,
  FolderOpenIcon,
  ChartGanttIcon,
  InboxIcon,
  IterationCcwIcon,
  KanbanIcon,
  LayoutDashboardIcon,
  LightbulbIcon,
  PlusIcon,
  SettingsIcon,
  SparklesIcon,
  TrendingUpIcon,
  UsersIcon,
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
import type { Project } from './types'
import { ProjectFiles } from '@/features/files/ProjectFiles'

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
  const knownViews = ['genel-bakis', 'takvim', 'gantt', 'sprintler', 'oneriler', 'dosyalar', 'ekip', ...(isProjectAdmin ? ['is-yuku', 'yapay-zeka'] : [])]
  const activeView = view && knownViews.includes(view) ? view : 'kanban'
  const progress = Math.min(
    100,
    Math.max(0, project.progress_percent || 0),
  )
  const progressLabel = progress.toLocaleString('tr-TR', { maximumFractionDigits: 1 })
  // Görev ekleme/önerme düğmesi görev listesi olan sekmelerde görünür
  const showTaskButton = ['kanban', 'takvim', 'gantt', 'oneriler'].includes(activeView)

  const tabs = [
    ['genel-bakis', 'Genel bakış', LayoutDashboardIcon],
    ['kanban', 'Kanban', KanbanIcon],
    ['takvim', 'Takvim', CalendarIcon],
    ['gantt', 'Gantt', ChartGanttIcon],
    // US-040: sprint planlama
    ['sprintler', 'Sprintler', IterationCcwIcon],
    // US-030 / US-031: görev önerileri
    ['oneriler', 'Öneriler', InboxIcon],
    // US-050: iş yükü dağılımı ve devir önerileri (yalnızca proje yöneticisi, sözleşme 12.4)
    ...(isProjectAdmin ? [['is-yuku', 'İş yükü', TrendingUpIcon] as const] : []),
    // US-051: toplantı notundan görev (yalnızca proje yöneticisi, sözleşme 13.2)
    ...(isProjectAdmin ? [['yapay-zeka', 'Yapay zekâ', SparklesIcon] as const] : []),
    // Proje belgeleri (ör. düzenlenip geri yüklenen sprint raporları) ve görev dosyaları
    ['dosyalar', 'Dosyalar', FolderOpenIcon],
    ['ekip', 'Ekip', UsersIcon],
  ] as const

  return (
    <div className="grid gap-6">
      <header className="grid gap-5 rounded-2xl bg-card p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-center gap-5">
          <ProgressRing value={progress} label={progressLabel} />

          <div className="min-w-0 flex-1">
            <p className="mb-1 text-sm font-semibold text-muted-foreground">
              <Link to="/projeler" className="hover:text-brand">Projeler</Link> / {project.name}
            </p>
            <h1 className="break-words text-2xl font-bold text-brand sm:text-3xl">
              {project.name}
            </h1>
            {project.description && (
              <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{project.description}</p>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            {showTaskButton && isProjectAdmin && (
              <TaskCreateDialog
                projectId={project.id}
                trigger={
                  <Button>
                    <PlusIcon />
                    Yeni görev
                  </Button>
                }
              />
            )}
            {/* US-030: ekip üyesi görev önerir, proje yöneticisi onaylar */}
            {showTaskButton && !isProjectAdmin && (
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
            )}
            {isProjectAdmin && (
              <>
                <Button asChild variant="outline">
                  <Link to={`/projeler/${project.id}/raporlar`}>
                    <BarChart3Icon className="size-4" />
                    Proje raporları
                  </Link>
                </Button>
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
              </>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
          <nav aria-label="Proje görünümleri" className="flex flex-wrap gap-1.5">
            {tabs.map(([value, label, Icon]) => {
              const to = value === 'kanban' ? `/projeler/${project.id}` : `/projeler/${project.id}/${value}`
              const active = activeView === value
              return (
                <Link
                  key={value}
                  to={to}
                  aria-current={active ? 'page' : undefined}
                  className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-bold transition-colors ${active ? 'bg-brand text-white dark:bg-primary' : 'text-muted-foreground hover:bg-secondary hover:text-brand'}`}
                >
                  <Icon className="size-4" />
                  {label}
                  {value === 'oneriler' && isProjectAdmin && <PendingCount projectId={project.id} />}
                </Link>
              )
            })}
          </nav>

        </div>
      </header>

      {isProjectAdmin && editing && (
        <section
          id="project-edit-panel"
          aria-label="Proje düzenleme"
          className="rounded-2xl bg-card p-5 shadow-sm sm:p-6"
        >
          <ProjectEditForm
            key={project.id}
            project={project}
            onClose={() => setEditing(false)}
          />
        </section>
      )}

      <section aria-label="Seçili proje görünümü" className="grid gap-5">
        <Suspense fallback={<p role="status">Görünüm yükleniyor…</p>}>
          {activeView === 'dosyalar' ? (
            <ProjectFiles projectId={project.id} />
          ) : activeView === 'genel-bakis' ? (
            <ProjectOverview project={project} isProjectAdmin={isProjectAdmin} />
          ) : activeView === 'ekip' ? (
            <div className="grid gap-6">
              <ProjectMembers projectId={project.id} />
              {isProjectAdmin && <ProjectInvitePanel projectId={project.id} />}
            </div>
          ) : activeView === 'takvim' ? <ProjectCalendar projectId={project.id} /> : activeView === 'gantt' ? <ProjectGantt projectId={project.id} /> : activeView === 'sprintler' ? <SprintPlanning projectId={project.id} /> : activeView === 'oneriler' ? <TaskProposals projectId={project.id} /> : activeView === 'yapay-zeka' ? <MeetingNotesTasks projectId={project.id} /> : activeView === 'is-yuku' ? <WorkloadBalance projectId={project.id} /> : <TaskSearch projectId={project.id} />}
        </Suspense>
      </section>
    </div>
  )
}

// Proje ilerlemesi: başlık kartındaki halka
function ProgressRing({ value, label }: { value: number; label: string }) {
  const circumference = 2 * Math.PI * 28
  return (
    <div
      role="progressbar"
      aria-label="Proje ilerlemesi"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      className="relative size-[76px] shrink-0"
    >
      <svg viewBox="0 0 72 72" className="size-full -rotate-90" aria-hidden="true">
        <circle cx="36" cy="36" r="28" fill="none" strokeWidth="7" className="stroke-secondary" />
        <circle
          cx="36"
          cy="36"
          r="28"
          fill="none"
          strokeWidth="7"
          strokeLinecap="round"
          className="stroke-primary"
          strokeDasharray={`${(value / 100) * circumference} ${circumference}`}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-heading text-base font-bold text-brand">
        %{label}
      </span>
    </div>
  )
}

// Genel bakış sekmesi: daha önce her sekmenin altında tekrar eden bloklar burada bir kez gösterilir
function ProjectOverview({ project, isProjectAdmin }: { project: Project; isProjectAdmin: boolean }) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="grid content-start gap-6 lg:col-span-2">
        <section
          aria-labelledby="project-info-title"
          className="grid gap-5 rounded-2xl bg-card p-5 shadow-sm sm:p-6"
        >
          <h2 id="project-info-title" className="text-lg font-semibold text-brand">
            Proje bilgileri
          </h2>

          <p className="whitespace-pre-wrap break-words text-sm text-muted-foreground">
            {project.description || 'Bu proje için açıklama eklenmemiş.'}
          </p>

          <dl className="grid gap-5 border-t pt-4 text-sm sm:grid-cols-2 xl:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">Başlangıç tarihi</dt>
              <dd className="mt-1 font-bold">{formatDate(project.start_date)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Bitiş tarihi</dt>
              <dd className="mt-1 font-bold">{formatDate(project.end_date)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Ekip üyesi sayısı</dt>
              <dd className="mt-1 font-bold">{project.member_count}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Oluşturan</dt>
              <dd className="mt-1 font-bold">{project.created_by?.full_name ?? 'Belirtilmedi'}</dd>
            </div>
          </dl>
        </section>

        <TaskInsights projectId={project.id} />
        <ProjectWeeklySummary projectId={project.id} />
      </div>

      <div className="grid content-start gap-6">
        <ActiveSprintProgress projectId={project.id} />
        {isProjectAdmin && <WorkloadSummary projectId={project.id} />}
      </div>
    </div>
  )
}

export function ProjectDetailPage() {
  const { projectId } = useParams()

  return <ProjectDetailContent key={projectId} />
}
