import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRightIcon, CheckIcon, Loader2Icon, TriangleAlertIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { UserAvatar } from '@/components/UserAvatar'
import happyMascot from '@/assets/chatbot/luno-mutlu.png'
import { taskKeys, tasksApi } from '@/features/tasks/api'
import { ApiError, api } from '@/lib/api'
import { cn } from '@/lib/utils'

interface UserSummary {
  id: number
  full_name: string
  avatar_url: string | null
}

// Sözleşme 12.4
interface WorkloadMember {
  user: UserSummary
  open_points: number
  capacity_points: number | null
  is_over_capacity: boolean
}

interface WorkloadSuggestion {
  task_id: number
  task_title: string
  from_user: UserSummary
  to_user: UserSummary
}

interface Workload {
  members: WorkloadMember[]
  suggestions: WorkloadSuggestion[]
}

const SCALE = 125 // grafik %125'e kadar çizilir
const TICKS = [0, 25, 50, 75, 100, 125]

function percent(points: number, capacity: number) {
  return Math.round((points / capacity) * 100)
}

// US-050 · Mockup: docs/tasarim/mockup/is-yuku-dagilimi.png
// Öneriler yalnızca öneridir (kural tabanlı, LLM yok); uygulanınca 6.6 ile atama değiştirilir.
export function WorkloadBalance({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient()
  // Zülal'in iş yükü özetiyle aynı anahtar: görev değişikliklerinde birlikte yenilenir
  const workload = useQuery({
    queryKey: ['tasks', 'workload', projectId],
    queryFn: () => api.get<Workload>(`/projects/${projectId}/workload`),
  })
  // Önerilen görevlerin puanı Kanban verisinden okunur (öneriler yalnızca To Do görevlerinden gelir)
  const board = useQuery({ queryKey: taskKeys.board(projectId), queryFn: () => tasksApi.board(projectId) })

  // Yoksayılan öneri seti; veri değişince öneriler yeniden görünür
  const [ignored, setIgnored] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [excluded, setExcluded] = useState<Set<number>>(new Set())

  const apply = useMutation({
    mutationFn: async (suggestions: WorkloadSuggestion[]) => {
      // Sırayla uygulanır; biri hata verirse kalanlar uygulanmaz
      for (const suggestion of suggestions) {
        await tasksApi.updateAssignee(suggestion.task_id, suggestion.to_user.id)
      }
      return suggestions.length
    },
    onSuccess: (count) => toast.success(`${count} görevin sorumlusu değiştirildi.`),
    onError: (error) =>
      toast.error(
        error instanceof ApiError && error.code === 'CAPACITY_EXCEEDED'
          ? `${error.message} Kalan devirler uygulanmadı.`
          : error instanceof ApiError
            ? error.message
            : 'Öneri uygulanamadı.',
      ),
    onSettled: () => {
      setEditing(false)
      setExcluded(new Set())
      void queryClient.invalidateQueries({ queryKey: taskKeys.all })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })

  if (workload.isPending) {
    return (
      <div role="status" className="grid gap-4 lg:grid-cols-2">
        <span className="sr-only">İş yükü yükleniyor…</span>
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    )
  }

  if (workload.isError) {
    return (
      <div className="grid gap-3">
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            {workload.error instanceof ApiError ? workload.error.message : 'İş yükü alınamadı.'}
          </AlertDescription>
        </Alert>
        <Button variant="outline" className="justify-self-start" onClick={() => void workload.refetch()}>
          Tekrar dene
        </Button>
      </div>
    )
  }

  const { members, suggestions } = workload.data
  const points = new Map(board.data?.columns.flatMap((column) => column.tasks).map((t) => [t.id, t.story_points ?? 0]))
  const signature = suggestions.map((s) => `${s.task_id}:${s.to_user.id}`).join(',')
  const visibleSuggestions = ignored === signature ? [] : suggestions
  const selected = visibleSuggestions.filter((s) => !excluded.has(s.task_id))
  const over = members.filter((m) => m.capacity_points !== null && m.open_points > m.capacity_points)

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <CapacityChart members={members} over={over} />
      <SuggestionPanel
        members={members}
        suggestions={visibleSuggestions}
        selected={selected}
        points={points}
        overCount={over.length}
        editing={editing}
        excluded={excluded}
        pending={apply.isPending}
        onToggle={(taskId) =>
          setExcluded((current) => {
            const next = new Set(current)
            if (next.has(taskId)) next.delete(taskId)
            else next.add(taskId)
            return next
          })
        }
        onEdit={() => setEditing((value) => !value)}
        onApply={() => apply.mutate(selected)}
        onIgnore={() => setIgnored(signature)}
      />
    </div>
  )
}

function CapacityChart({ members, over }: { members: WorkloadMember[]; over: WorkloadMember[] }) {
  return (
    <section aria-labelledby="capacity-chart-title" className="grid content-start gap-4 rounded-2xl bg-card shadow-sm p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="capacity-chart-title" className="text-lg font-semibold">
            Ekip kapasitesi
          </h3>
          <p className="text-sm text-muted-foreground">Açık efor / kapasite (puan)</p>
        </div>
        <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
          {members.length} ekip üyesi
        </span>
      </div>

      {members.length === 0 ? (
        <p className="text-sm text-muted-foreground">İş yükü gösterilecek üye yok.</p>
      ) : (
        <div className="grid gap-1">
          <div className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_3.5rem] gap-3 text-[11px] text-muted-foreground" aria-hidden="true">
            <span />
            <span className="relative h-4">
              {TICKS.map((tick) => (
                <span
                  key={tick}
                  className={cn('absolute -translate-x-1/2', tick === 100 && 'font-semibold text-brand')}
                  style={{ left: `${(tick / SCALE) * 100}%` }}
                >
                  %{tick}
                </span>
              ))}
            </span>
            <span />
          </div>
          <ul className="grid gap-4">
            {members.map((member) => {
              const capacity = member.capacity_points
              const value = capacity === null ? null : percent(member.open_points, capacity)
              return (
                <li key={member.user.id} className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_3.5rem] items-center gap-3">
                  <span className="flex min-w-0 items-center gap-2">
                    <UserAvatar user={member.user} className="size-8 text-[10px]" />
                    <span className="grid min-w-0">
                      <span className="truncate text-sm font-medium">{member.user.full_name}</span>
                      <span className="text-xs text-muted-foreground">
                        {member.open_points} / {capacity ?? '—'} puan
                      </span>
                    </span>
                  </span>
                  <span className="relative h-3 rounded-full bg-secondary/60">
                    {/* %100 çizgisi */}
                    <span
                      className="absolute -top-1.5 -bottom-1.5 w-px bg-foreground/40"
                      style={{ left: `${(100 / SCALE) * 100}%` }}
                      aria-hidden="true"
                    />
                    {value !== null && (
                      <span
                        className={cn('absolute inset-y-0 left-0 rounded-full', member.is_over_capacity ? 'bg-destructive' : 'bg-primary')}
                        style={{ width: `${(Math.min(value, SCALE) / SCALE) * 100}%` }}
                      />
                    )}
                  </span>
                  <span
                    className={cn(
                      'text-right text-sm font-semibold',
                      member.is_over_capacity ? 'text-destructive' : 'text-foreground',
                      value === null && 'text-xs font-normal text-muted-foreground',
                    )}
                  >
                    {value === null ? 'Tanımsız' : `%${value}`}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      {over.map((member) => (
        <p key={member.user.id} role="alert" className="flex items-center gap-2 rounded-xl bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800">
          <TriangleAlertIcon className="size-4 shrink-0" />
          {member.user.full_name} kapasite sınırının {member.open_points - (member.capacity_points ?? 0)} puan üzerinde.
        </p>
      ))}
    </section>
  )
}

function SuggestionPanel({
  members,
  suggestions,
  selected,
  points,
  overCount,
  editing,
  excluded,
  pending,
  onToggle,
  onEdit,
  onApply,
  onIgnore,
}: {
  members: WorkloadMember[]
  suggestions: WorkloadSuggestion[]
  selected: WorkloadSuggestion[]
  points: Map<number, number>
  overCount: number
  editing: boolean
  excluded: Set<number>
  pending: boolean
  onToggle: (taskId: number) => void
  onEdit: () => void
  onApply: () => void
  onIgnore: () => void
}) {
  // Seçilen devirler uygulanırsa yükler nasıl değişir
  const after = new Map(members.map((m) => [m.user.id, m.open_points]))
  for (const s of selected) {
    const p = points.get(s.task_id) ?? 0
    after.set(s.from_user.id, (after.get(s.from_user.id) ?? 0) - p)
    after.set(s.to_user.id, (after.get(s.to_user.id) ?? 0) + p)
  }
  const affected = members.filter(
    (m) => m.capacity_points !== null && selected.some((s) => s.from_user.id === m.user.id || s.to_user.id === m.user.id),
  )
  const totalPoints = suggestions.reduce((sum, s) => sum + (points.get(s.task_id) ?? 0), 0)
  const first = suggestions[0]
  const firstMember = first && members.find((m) => m.user.id === first.from_user.id)
  const sameRoute = suggestions.every((s) => s.from_user.id === first?.from_user.id && s.to_user.id === first?.to_user.id)

  let headline = 'Ekip dengeli görünüyor'
  let message = 'Kapasitesini aşan üye yok. Yeni görev atarken kapasite uyarıları seni bilgilendirir.'
  if (suggestions.length > 0) {
    headline = 'İş yükünü dengele'
    message =
      sameRoute && firstMember?.capacity_points
        ? `${first.from_user.full_name} kişisinin yükü %${percent(firstMember.open_points, firstMember.capacity_points)}. ${suggestions.length} görevi ${first.to_user.full_name} kişisine devretmeyi öneririm.`
        : `${suggestions.length} görev devriyle kapasitesi aşılan üyelerin yükünü dengeleyebiliriz.`
  } else if (overCount > 0) {
    headline = 'Uygun devir bulunamadı'
    message = 'Kapasitesi aşılan üye var ama taşınabilecek (henüz başlanmamış, puanlı) görev ya da yeri olan üye yok.'
  }

  return (
    <section aria-labelledby="workload-suggestion-title" className="grid content-start gap-5 rounded-2xl bg-card shadow-sm p-5">
      <div className="flex items-center gap-4 rounded-xl bg-secondary p-4">
        <img src={happyMascot} alt="" className="size-24 shrink-0 object-contain" />
        <div>
          <p className="text-xs font-semibold tracking-widest text-brand uppercase">Luno önerisi</p>
          <h3 id="workload-suggestion-title" className="text-lg font-semibold">
            {headline}
          </h3>
          <p className="text-sm text-muted-foreground">{message}</p>
        </div>
      </div>

      {suggestions.length > 0 && (
        <>
          <div className="grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <h4 className="font-semibold">Önerilen görev devirleri</h4>
              <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground">
                {suggestions.length} görev · {totalPoints} puan
              </span>
            </div>
            <ul className="grid gap-2">
              {suggestions.map((s) => (
                <li
                  key={s.task_id}
                  className={cn(
                    'grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 rounded-lg border px-3 py-2 text-sm',
                    excluded.has(s.task_id) && 'opacity-50',
                  )}
                >
                  {editing ? (
                    <input
                      type="checkbox"
                      className="size-4 accent-primary"
                      checked={!excluded.has(s.task_id)}
                      onChange={() => onToggle(s.task_id)}
                      aria-label={`${s.task_title} devrini uygula`}
                    />
                  ) : (
                    <span className="font-semibold text-brand">#{s.task_id}</span>
                  )}
                  <span className="min-w-0 truncate font-medium">
                    {s.task_title}
                    <span className="ml-2 text-xs font-normal text-muted-foreground">{points.get(s.task_id) ?? '?'} puan</span>
                  </span>
                  <span className="flex items-center gap-1 text-xs text-muted-foreground">
                    {s.from_user.full_name.split(' ')[0]}
                    <ArrowRightIcon className="size-3" />
                    {s.to_user.full_name.split(' ')[0]}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          {affected.length > 0 && (
            <div className="grid gap-2">
              <div className="grid grid-cols-[minmax(0,1fr)_4rem_1.5rem_4rem] text-xs font-semibold text-muted-foreground">
                <h4 className="text-base text-foreground">Kapasite etkisi</h4>
                <span className="self-end text-center">ÖNCE</span>
                <span />
                <span className="self-end text-center">SONRA</span>
              </div>
              <ul className="grid gap-2">
                {affected.map((m) => {
                  const before = percent(m.open_points, m.capacity_points!)
                  const next = percent(after.get(m.user.id) ?? m.open_points, m.capacity_points!)
                  return (
                    <li
                      key={m.user.id}
                      className="grid grid-cols-[minmax(0,1fr)_4rem_1.5rem_4rem] items-center rounded-lg border bg-secondary/30 px-3 py-2.5 text-sm"
                    >
                      <span className="truncate font-medium">{m.user.full_name}</span>
                      <span className={cn('text-center', before > 100 ? 'text-destructive' : 'text-muted-foreground')}>%{before}</span>
                      <ArrowRightIcon className="size-4 justify-self-center text-muted-foreground" />
                      <span className={cn('text-center font-semibold', next > 100 ? 'text-destructive' : 'text-emerald-700')}>%{next}</span>
                    </li>
                  )
                })}
              </ul>
            </div>
          )}

          <div className="grid gap-2 border-t pt-4">
            <div className="flex flex-wrap gap-2">
              <Button onClick={onApply} disabled={pending || selected.length === 0}>
                {pending ? <Loader2Icon className="animate-spin" /> : <CheckIcon />}
                {selected.length === suggestions.length ? 'Öneriyi uygula' : `${selected.length} devri uygula`}
              </Button>
              <Button variant="outline" onClick={onEdit} disabled={pending}>
                {editing ? 'Seçimi bitir' : 'Düzenle'}
              </Button>
              <Button variant="outline" onClick={onIgnore} disabled={pending}>
                Yoksay
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">Öneri uygulandığında görevlerin sorumluları değişir.</p>
          </div>
        </>
      )}
    </section>
  )
}
