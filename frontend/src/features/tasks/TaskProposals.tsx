import { useState } from 'react'
import { Link } from 'react-router'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { InboxIcon, Loader2Icon } from 'lucide-react'
import { toast } from 'sonner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { UserAvatar } from '@/components/UserAvatar'
import { useAuth } from '@/features/auth/auth-context'
import { ApiError } from '@/lib/api'
import { cn } from '@/lib/utils'
import { taskKeys, tasksApi, type ApproveTaskInput } from './api'
import {
  PRIORITY_LABELS,
  STORY_POINT_OPTIONS,
  TASK_STATUS_LABELS,
  type StoryPoints,
  type Task,
  type TaskPriority,
} from './types'
import { useProposals } from './use-proposals'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'

const REASON_LIMIT = 500
const selectClass = 'h-9 w-full rounded-md border bg-background px-3 text-sm'

// "3 puan · Orta öncelik"
function proposalMeta(task: Task) {
  const parts = [
    task.story_points !== null ? `${task.story_points} puan` : null,
    task.priority ? `${PRIORITY_LABELS[task.priority]} öncelik` : null,
  ].filter(Boolean)
  return parts.length ? parts.join(' · ') : 'Efor ve öncelik belirtilmedi'
}

// US-030 (öneri durumu) ve US-031 (yöneticinin kararı) · sözleşme 6.2, 6.8, 6.9
// Mockup: docs/tasarim/mockup/gorev-onerme-onaylama.png
export function TaskProposals({ projectId }: { projectId: number }) {
  const { user } = useAuth()
  const isProjectAdmin = useIsProjectAdmin(projectId)
  const queryClient = useQueryClient()
  const proposals = useProposals(projectId)

  const refresh = (task: Task) => {
    queryClient.setQueryData(taskKeys.detail(task.id), task)
    void queryClient.invalidateQueries({ queryKey: taskKeys.proposals(projectId) })
    void queryClient.invalidateQueries({ queryKey: taskKeys.board(projectId) })
    void queryClient.invalidateQueries({ queryKey: ['projects'] })
  }

  const approve = useMutation({
    mutationFn: ({ task, changes }: { task: Task; changes?: ApproveTaskInput }) => tasksApi.approve(task.id, changes),
    onSuccess: (task) => {
      refresh(task)
      toast.success(`"${task.title}" onaylandı, Kanban'ın To Do sütununa eklendi.`)
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : 'Öneri onaylanamadı.'),
  })

  const reject = useMutation({
    mutationFn: ({ task, reason }: { task: Task; reason: string | null }) => tasksApi.reject(task.id, reason),
    onSuccess: (task) => {
      refresh(task)
      toast.success(`"${task.title}" önerisi reddedildi.`)
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : 'Öneri reddedilemedi.'),
  })

  if (proposals.isPending) {
    return (
      <div role="status" className="grid gap-3">
        <span className="sr-only">Öneriler yükleniyor…</span>
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
      </div>
    )
  }

  if (proposals.isError) {
    return (
      <div className="grid gap-3">
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            {proposals.error instanceof ApiError ? proposals.error.message : 'Öneriler alınamadı.'}
          </AlertDescription>
        </Alert>
        <Button variant="outline" className="justify-self-start" onClick={() => void proposals.refetch()}>
          Tekrar dene
        </Button>
      </div>
    )
  }

  // Ekip üyesi yalnızca kendi önerilerini görür
  const visible = isProjectAdmin ? proposals.data.items : proposals.data.items.filter((task) => task.created_by?.id === user?.id)
  const pending = visible.filter((task) => task.status === 'ONAY_BEKLIYOR')
  const rejected = visible.filter((task) => task.status === 'REDDEDILDI')
  const busyId = approve.isPending
    ? approve.variables?.task.id
    : reject.isPending
      ? reject.variables?.task.id
      : null

  return (
    <section aria-labelledby="proposals-title" className="grid gap-4">
      <div>
        <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          {isProjectAdmin ? 'Yönetici görünümü' : 'Ekip üyesi görünümü'}
        </p>
        <h3 id="proposals-title" className="text-lg font-semibold text-brand">
          {isProjectAdmin ? 'Onay bekleyen görevler' : 'Önerilerim'}
        </h3>
        <p className="text-sm text-muted-foreground">
          {isProjectAdmin
            ? 'Ekip üyelerinin önerdiği görevler. Onaylananlar Kanban panosuna eklenir.'
            : 'Önerdiğin görevler yönetici karar verene kadar burada bekler.'}
        </p>
      </div>

      {pending.length === 0 ? (
        <p className="flex items-center gap-2 rounded-xl border border-dashed p-6 text-sm text-muted-foreground">
          <InboxIcon className="size-4" />
          {isProjectAdmin ? 'Onay bekleyen öneri yok.' : 'Onay bekleyen önerin yok.'}
        </p>
      ) : (
        <ul className="grid gap-3">
          {pending.map((task) => (
            <ProposalCard
              key={task.id}
              task={task}
              canDecide={isProjectAdmin}
              busy={busyId === task.id}
              onApprove={(changes) => approve.mutate({ task, changes })}
              onReject={(reason) => reject.mutate({ task, reason })}
            />
          ))}
        </ul>
      )}

      {rejected.length > 0 && (
        <ul className="grid gap-2" aria-label="Reddedilen öneriler">
          {rejected.map((task) => (
            <li key={task.id} className="flex items-center justify-between gap-3 rounded-2xl bg-card shadow-sm px-4 py-3">
              <Link to={`/gorevler/${task.id}`} className="min-w-0 truncate font-medium hover:text-brand hover:underline">
                {task.title}
              </Link>
              <StatusBadge task={task} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function StatusBadge({ task }: { task: Task }) {
  return (
    <span
      className={cn(
        'shrink-0 rounded-md px-2 py-0.5 text-xs font-medium',
        task.status === 'REDDEDILDI' ? 'bg-destructive/10 text-destructive' : 'bg-amber-50 text-amber-700',
      )}
    >
      {TASK_STATUS_LABELS[task.status]}
    </span>
  )
}

function ProposalCard({
  task,
  canDecide,
  busy,
  onApprove,
  onReject,
}: {
  task: Task
  canDecide: boolean
  busy: boolean
  onApprove: (changes?: ApproveTaskInput) => void
  onReject: (reason: string | null) => void
}) {
  const [mode, setMode] = useState<'view' | 'edit' | 'reject'>('view')
  const [title, setTitle] = useState(task.title)
  const [priority, setPriority] = useState<TaskPriority | null>(task.priority)
  const [points, setPoints] = useState<StoryPoints | null>(task.story_points)
  const [reason, setReason] = useState('')
  const titleInvalid = title.trim().length < 2

  // Düzenlemede yalnızca değişen alanlar gönderilir (sözleşme 6.8)
  const approveWithChanges = () => {
    const changes: ApproveTaskInput = {}
    if (title.trim() !== task.title) changes.title = title.trim()
    if (priority !== task.priority && priority !== null) changes.priority = priority
    if (points !== task.story_points && points !== null) changes.story_points = points
    onApprove(Object.keys(changes).length ? changes : undefined)
  }

  return (
    <li className="grid gap-3 rounded-2xl bg-card shadow-sm p-5">
      <div className="flex items-start justify-between gap-3">
        <Link to={`/gorevler/${task.id}`} className="min-w-0 break-words font-semibold hover:text-brand hover:underline">
          {task.title}
        </Link>
        <StatusBadge task={task} />
      </div>
      {task.description && <p className="line-clamp-2 text-sm text-muted-foreground">{task.description}</p>}
      {task.created_by && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <UserAvatar user={task.created_by} className="size-7 text-[10px]" />
          Öneren: {task.created_by.full_name}
        </p>
      )}
      <p className="text-xs text-muted-foreground">{proposalMeta(task)}</p>

      {mode === 'edit' && (
        <div className="grid gap-3 rounded-lg bg-secondary/50 p-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div className="grid gap-1">
            <Label htmlFor={`proposal-title-${task.id}`}>Başlık</Label>
            <Input
              id={`proposal-title-${task.id}`}
              value={title}
              maxLength={200}
              aria-invalid={titleInvalid}
              onChange={(event) => setTitle(event.target.value)}
            />
          </div>
          <div className="grid gap-1">
            <Label htmlFor={`proposal-priority-${task.id}`}>Öncelik</Label>
            <select
              id={`proposal-priority-${task.id}`}
              className={selectClass}
              value={priority ?? ''}
              onChange={(event) => setPriority((event.target.value || null) as TaskPriority | null)}
            >
              <option value="">Belirtilmedi</option>
              {Object.entries(PRIORITY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1">
            <Label htmlFor={`proposal-points-${task.id}`}>Efor (puan)</Label>
            <select
              id={`proposal-points-${task.id}`}
              className={selectClass}
              value={points ?? ''}
              onChange={(event) => setPoints(event.target.value ? (Number(event.target.value) as StoryPoints) : null)}
            >
              <option value="">Belirtilmedi</option>
              {STORY_POINT_OPTIONS.map((value) => (
                <option key={value} value={value}>
                  {value} puan
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {mode === 'reject' && (
        <div className="grid gap-1.5">
          <Label htmlFor={`proposal-reason-${task.id}`}>Ret nedeni (isteğe bağlı)</Label>
          <Textarea
            id={`proposal-reason-${task.id}`}
            rows={2}
            maxLength={REASON_LIMIT}
            placeholder="Reddetme nedenini yaz…"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            autoFocus
          />
          <span className="justify-self-end text-xs text-muted-foreground">
            {reason.length} / {REASON_LIMIT} · Öneren kişiye bildirimle iletilir
          </span>
        </div>
      )}

      {canDecide && (
        <div className="flex flex-wrap items-center gap-2">
          {mode === 'reject' ? (
            <>
              <Button size="sm" variant="destructive" disabled={busy} onClick={() => onReject(reason.trim() || null)}>
                {busy && <Loader2Icon className="animate-spin" />}
                Reddetmeyi onayla
              </Button>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => setMode('view')}>
                Vazgeç
              </Button>
            </>
          ) : (
            <>
              <Button
                size="sm"
                disabled={busy || (mode === 'edit' && titleInvalid)}
                onClick={mode === 'edit' ? approveWithChanges : () => onApprove()}
              >
                {busy && <Loader2Icon className="animate-spin" />}
                {mode === 'edit' ? 'Kaydet ve onayla' : 'Onayla'}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => setMode(mode === 'edit' ? 'view' : 'edit')}
              >
                {mode === 'edit' ? 'Düzenlemeyi kapat' : 'Düzenle'}
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="text-destructive hover:text-destructive"
                disabled={busy}
                onClick={() => setMode('reject')}
              >
                Reddet
              </Button>
            </>
          )}
        </div>
      )}
    </li>
  )
}
