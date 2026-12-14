import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2Icon, Loader2Icon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { membersApi } from '@/features/projects/members-api'
import { taskKeys, tasksApi } from '@/features/tasks/api'
import { capacityWarningFrom, type CapacityWarning } from '@/features/tasks/capacity'
import { CapacityWarningDialog } from '@/features/tasks/CapacityWarningDialog'
import { PRIORITY_LABELS } from '@/features/tasks/types'
import { ApiError } from '@/lib/api'
import type { ProposedAction } from './types'

export type ActionState = 'open' | 'done' | 'dismissed'

// Backend endpoint'i yazar ("POST /projects/3/tasks"); yalnızca bu biçim kabul edilir
function targetProject(action: ProposedAction, fallback: number) {
  const match = /^POST \/projects\/(\d+)\/tasks$/.exec(action.endpoint)
  return match ? Number(match[1]) : fallback
}

// US-054 / FR-086: chatbot'un önerdiği işlem. Onaylanana kadar hiçbir şey kaydedilmez;
// onaylanınca normal görev oluşturma uç noktası (6.2) çağrılır.
export function ChatActionCard({
  action,
  projectId,
  state,
  onStateChange,
}: {
  action: ProposedAction
  projectId: number
  state: ActionState
  onStateChange: (state: ActionState) => void
}) {
  const queryClient = useQueryClient()
  const target = targetProject(action, projectId)
  // Teslim tarihi çözülebildiyse seçili gelir, yoksa kullanıcı seçer (sözleşme 13.7)
  const [dueDate, setDueDate] = useState(action.payload.due_date ?? '')
  const [capacity, setCapacity] = useState<CapacityWarning | null>(null)

  const members = useQuery({
    queryKey: ['projects', 'members', target],
    queryFn: () => membersApi.list(target),
    enabled: action.payload.assignee_id !== undefined,
  })
  const assignee = members.data?.find((member) => member.user.id === action.payload.assignee_id)?.user

  const create = useMutation({
    mutationFn: ({ assigneeId, confirm = false }: { assigneeId: number | null; confirm?: boolean }) =>
      tasksApi.create(target, {
        description: null,
        start_date: null,
        ...action.payload,
        assignee_id: assigneeId,
        due_date: dueDate || null,
        ...(confirm ? { confirm_over_capacity: true } : {}),
      }),
    onSuccess: (task) => {
      setCapacity(null)
      onStateChange('done')
      queryClient.setQueryData(taskKeys.detail(task.id), task)
      void queryClient.invalidateQueries({ queryKey: taskKeys.all })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      toast.success(`"${task.title}" görevi oluşturuldu.`)
    },
    onError: (error) => {
      const warning = capacityWarningFrom(error)
      if (warning) {
        setCapacity(warning)
        return
      }
      toast.error(error instanceof ApiError ? error.message : 'Görev oluşturulamadı.')
    },
  })

  if (state === 'done') {
    return (
      <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-emerald-700">
        <CheckCircle2Icon className="size-3.5" />
        Görev oluşturuldu
      </p>
    )
  }
  if (state === 'dismissed') {
    return <p className="mt-2 text-xs text-muted-foreground">Öneri uygulanmadı.</p>
  }

  const inputId = `chat-due-${action.payload.title.replace(/\W+/g, '-')}-${target}`
  const assigneeId = action.payload.assignee_id ?? null

  return (
    <div className="mt-3 grid gap-2 rounded-lg border border-primary/20 bg-background p-3 text-sm">
      <p className="font-medium text-brand">{action.description}</p>
      <dl className="grid gap-1 text-xs text-muted-foreground">
        <div className="flex gap-1">
          <dt>Görev:</dt>
          <dd className="font-medium text-foreground">{action.payload.title}</dd>
        </div>
        {assigneeId !== null && (
          <div className="flex gap-1">
            <dt>Sorumlu:</dt>
            <dd className="text-foreground">{assignee?.full_name ?? 'Proje üyesi'}</dd>
          </div>
        )}
        {action.payload.priority && (
          <div className="flex gap-1">
            <dt>Öncelik:</dt>
            <dd className="text-foreground">{PRIORITY_LABELS[action.payload.priority]}</dd>
          </div>
        )}
        {action.payload.story_points && (
          <div className="flex gap-1">
            <dt>Efor:</dt>
            <dd className="text-foreground">{action.payload.story_points} puan</dd>
          </div>
        )}
      </dl>
      <div className="grid gap-1">
        <label htmlFor={inputId} className="text-xs font-medium">
          Teslim tarihi
        </label>
        <Input
          id={inputId}
          type="date"
          className="h-8"
          value={dueDate}
          onChange={(event) => setDueDate(event.target.value)}
          disabled={create.isPending}
        />
        {!action.payload.due_date && (
          <span className="text-xs text-amber-700">Tarih anlaşılamadı. Onaylamadan önce teslim tarihini seç.</span>
        )}
      </div>
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="ghost" disabled={create.isPending} onClick={() => onStateChange('dismissed')}>
          Vazgeç
        </Button>
        <Button size="sm" disabled={create.isPending || !dueDate} onClick={() => create.mutate({ assigneeId })}>
          {create.isPending && <Loader2Icon className="animate-spin" />}
          Onayla
        </Button>
      </div>

      <CapacityWarningDialog
        warning={capacity}
        taskTitle={action.payload.title}
        pending={create.isPending}
        onCancel={() => setCapacity(null)}
        onConfirm={() => create.mutate({ assigneeId, confirm: true })}
        onAssignSuggested={(userId) => create.mutate({ assigneeId: userId })}
      />
    </div>
  )
}
