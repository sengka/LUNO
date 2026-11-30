import { Loader2Icon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { UserAvatar } from '@/components/UserAvatar'
import type { CapacityWarning } from './capacity'

interface CapacityWarningDialogProps {
  warning: CapacityWarning | null
  taskTitle: string
  pending?: boolean
  onCancel: () => void
  // "Yine de ata": aynı istek confirm_over_capacity: true ile tekrar gönderilir (sözleşme 6.6)
  onConfirm: () => void
  // "Bu kişiye ata": önerilen üyeye normal atama
  onAssignSuggested: (userId: number) => void
}

// US-025 · Mockup: docs/tasarim/mockup/kapasite-uyarisi.png ("Görevi ata" penceresi)
export function CapacityWarningDialog({
  warning,
  taskTitle,
  pending = false,
  onCancel,
  onConfirm,
  onAssignSuggested,
}: CapacityWarningDialogProps) {
  const details = warning?.details

  return (
    <Dialog
      open={warning !== null}
      onOpenChange={(open) => {
        if (!open && !pending) onCancel()
      }}
    >
      <DialogContent className="sm:max-w-lg" showCloseButton={!pending}>
        <DialogHeader>
          <DialogTitle className="text-brand">Görevi ata</DialogTitle>
          <DialogDescription className="font-medium text-foreground">
            {taskTitle}
            {details && ` (${details.task_points} puan)`}
          </DialogDescription>
        </DialogHeader>

        {details && (
          <div className="grid gap-4">
            <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {warning.message}
            </p>

            <CapacityBar details={details} />

            {details.suggested_members.length > 0 && (
              <section className="grid gap-2" aria-labelledby="suggested-title">
                <h3 id="suggested-title" className="text-sm font-semibold text-brand">
                  Önerilen üyeler
                </h3>
                <ul className="grid gap-2">
                  {details.suggested_members.map((member) => (
                    <li key={member.user.id} className="flex items-center gap-3">
                      <UserAvatar user={member.user} className="size-8 text-xs" />
                      <span className="grid min-w-0 flex-1">
                        <span className="truncate text-sm font-medium">{member.user.full_name}</span>
                        <span className="text-xs text-muted-foreground">
                          {member.capacity_points === null
                            ? `${member.total_points} puan · kapasite tanımsız`
                            : `${member.total_points} / ${member.capacity_points} puan · Atama sonrası ${member.total_points + details.task_points} / ${member.capacity_points}`}
                        </span>
                      </span>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={pending}
                        onClick={() => onAssignSuggested(member.user.id)}
                      >
                        Bu kişiye ata
                      </Button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}

        <DialogFooter>
          <Button variant="secondary" disabled={pending} onClick={onCancel}>
            Vazgeç
          </Button>
          <Button disabled={pending} onClick={onConfirm}>
            {pending && <Loader2Icon className="animate-spin" />}
            Yine de ata
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// Mevcut iş (mor) + bu görev (açık mor) + aşan kısım (turuncu)
function CapacityBar({ details }: { details: NonNullable<CapacityWarning['details']> }) {
  const { user, current_points, task_points, total_points, capacity_points } = details
  const scale = Math.max(total_points, capacity_points, 1)
  const pct = (value: number) => `${(Math.max(0, value) / scale) * 100}%`
  const over = Math.max(0, total_points - capacity_points)
  // Bu görevin kapasiteye sığan kısmı
  const taskWithin = Math.max(0, Math.min(task_points, capacity_points - current_points))
  const currentWithin = Math.min(current_points, capacity_points)
  const currentOver = Math.max(0, current_points - capacity_points)

  return (
    <div className="grid gap-2 rounded-xl bg-secondary/50 p-3">
      <div className="flex items-center gap-3">
        <UserAvatar user={user} className="size-8 text-xs" />
        <span className="grid min-w-0 flex-1">
          <span className="truncate text-sm font-medium">{user.full_name}</span>
          <span className="text-xs text-muted-foreground">
            Açık görevler: {current_points} + bu görev: {task_points}
          </span>
        </span>
        <span className="text-sm font-semibold text-amber-700">
          {total_points} / {capacity_points}
        </span>
      </div>
      <div
        role="img"
        aria-label={`${total_points} / ${capacity_points} puan`}
        className="flex h-2 overflow-hidden rounded-full bg-background"
      >
        <span className="bg-primary" style={{ width: pct(currentWithin) }} />
        <span className="bg-primary/35" style={{ width: pct(taskWithin) }} />
        <span className="bg-amber-500" style={{ width: pct(over || currentOver) }} />
      </div>
      <span className="text-xs text-amber-700">
        Kapasite: {capacity_points} puan · {over} puan aşım
      </span>
    </div>
  )
}
