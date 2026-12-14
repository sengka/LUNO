import { useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FileTextIcon, Loader2Icon } from 'lucide-react'
import { toast } from 'sonner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { ApiError } from '@/lib/api'
import { sprintsApi } from './api'
import type { Sprint, SprintMeetingType, SprintReportDefaults, SprintReportInput, SprintReportMeeting } from './types'

const MEETING_LABELS: Record<SprintMeetingType, string> = {
  SPRINT_PLANNING: 'Sprint toplantısı',
  SPRINT_REVIEW: 'Sprint review',
  RETROSPECTIVE: 'Retrospektif',
}
const ROLE_LABELS = { YONETICI: 'Proje yöneticisi', EKIP_UYESI: 'Ekip üyesi' } as const
const NOTE_LIMIT = 500
const LIVE_NOTE_LIMIT = 1000

export const REPORT_AI_WARNING = "Rapor indirildi ama yapay zekâ bölümleri doldurulamadı; Word'de elle tamamlayın."

// Sözleşme 11.5: hata mesajları. 429 için plandaki metin, diğerlerinde backend'in mesajı
function reportErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.code === 'RATE_LIMITED') return 'Çok fazla istek, biraz sonra tekrar deneyin.'
  if (error instanceof Error && error.message) return error.message
  return 'Sprint raporu oluşturulamadı. Lütfen tekrar dene.'
}

// Sözleşme 11.4 – 11.5: "Rapor bilgileri" penceresi. Yalnızca proje yöneticisine gösterilir.
export function SprintReportDialog({ sprint }: { sprint: Sprint }) {
  const [open, setOpen] = useState(false)
  const [generating, setGenerating] = useState(false)

  const defaults = useQuery({
    queryKey: ['tasks', 'sprint-report-defaults', sprint.id],
    queryFn: () => sprintsApi.reportDefaults(sprint.id),
    enabled: open,
    retry: false,
    // Pencere her açıldığında güncel üye listesi ve tarihler gelir
    staleTime: 0,
  })

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        // Rapor hazırlanırken pencere kapatılamaz
        if (!generating) setOpen(next)
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          <FileTextIcon className="size-4" />
          Sprint raporu oluştur
        </Button>
      </DialogTrigger>
      <DialogContent
        className="max-h-[90vh] overflow-y-auto sm:max-w-2xl"
        showCloseButton={!generating}
        onEscapeKeyDown={(event) => generating && event.preventDefault()}
        onInteractOutside={(event) => generating && event.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>Rapor bilgileri</DialogTitle>
          <DialogDescription>
            {sprint.name} raporu Word dosyası olarak iner. Toplantı bilgilerini gerekirse düzelt.
          </DialogDescription>
        </DialogHeader>

        {defaults.isPending && (
          <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2Icon className="size-4 animate-spin" />
            Rapor bilgileri yükleniyor…
          </p>
        )}
        {defaults.isError && (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{reportErrorMessage(defaults.error)}</AlertDescription>
          </Alert>
        )}
        {defaults.isSuccess && (
          <ReportForm
            key={defaults.dataUpdatedAt}
            sprintId={sprint.id}
            defaults={defaults.data}
            onPendingChange={setGenerating}
            onDone={() => setOpen(false)}
            onCancel={() => setOpen(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

interface ReportFormProps {
  sprintId: number
  defaults: SprintReportDefaults
  onPendingChange: (pending: boolean) => void
  onDone: () => void
  onCancel: () => void
}

function ReportForm({ sprintId, defaults, onPendingChange, onDone, onCancel }: ReportFormProps) {
  const [meetings, setMeetings] = useState<SprintReportMeeting[]>(defaults.meetings)
  const [liveNote, setLiveNote] = useState(defaults.live_env_note)
  const [formError, setFormError] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: (input: SprintReportInput) => sprintsApi.createReport(sprintId, input),
    onMutate: () => {
      setFormError(null)
      onPendingChange(true)
    },
    onSettled: () => onPendingChange(false),
    onSuccess: ({ aiFilled }) => {
      // Düzenlenen rapor projenin Dosyalar sekmesine geri yüklenebilir
      const hint = { description: "Word'de düzenledikten sonra projenin Dosyalar sekmesine yükleyebilirsin." }
      if (aiFilled) toast.success('Sprint raporu indirildi.', hint)
      else toast.warning(REPORT_AI_WARNING, { ...hint, duration: 10000 })
      onDone()
    },
    onError: (error) => setFormError(reportErrorMessage(error)),
  })

  const updateMeeting = (type: SprintMeetingType, change: Partial<SprintReportMeeting>) =>
    setMeetings((current) => current.map((m) => (m.type === type ? { ...m, ...change } : m)))

  const toggleParticipant = (meeting: SprintReportMeeting, memberId: number) => {
    const ids = meeting.participant_ids.includes(memberId)
      ? meeting.participant_ids.filter((id) => id !== memberId)
      : [...meeting.participant_ids, memberId]
    updateMeeting(meeting.type, { participant_ids: ids })
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    for (const meeting of meetings) {
      const label = MEETING_LABELS[meeting.type]
      if (!meeting.date) return setFormError(`${label} için tarih seç.`)
      if (meeting.participant_ids.length === 0) return setFormError(`${label} için en az bir katılımcı seç.`)
    }
    create.mutate({ meetings, live_env_note: liveNote.trim() })
  }

  const pending = create.isPending

  return (
    <form onSubmit={handleSubmit} noValidate className="grid gap-5">
      <p className="text-sm">
        <span className="text-muted-foreground">Hazırlayan: </span>
        <span className="font-bold">
          {defaults.prepared_by.full_name} ({ROLE_LABELS[defaults.prepared_by.project_role]})
        </span>
      </p>

      <fieldset disabled={pending} className="grid gap-4">
        <legend className="mb-2 font-heading text-base font-semibold text-brand">Toplantılar</legend>
        {meetings.map((meeting) => {
          const label = MEETING_LABELS[meeting.type]
          const dateId = `report-${meeting.type}-date`
          const noteId = `report-${meeting.type}-notes`
          return (
            <section key={meeting.type} aria-label={label} className="grid gap-3 rounded-xl bg-secondary/50 p-4">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <h3 className="text-sm font-bold">{label}</h3>
                <label htmlFor={dateId} className="grid gap-1 text-xs font-semibold text-muted-foreground">
                  Tarih
                  <Input
                    id={dateId}
                    type="date"
                    value={meeting.date}
                    onChange={(e) => updateMeeting(meeting.type, { date: e.target.value })}
                    className="w-44 bg-card"
                  />
                </label>
              </div>

              <fieldset className="grid gap-1.5">
                <legend className="text-xs font-semibold text-muted-foreground">Katılımcılar</legend>
                <div className="flex flex-wrap gap-2">
                  {defaults.members.map((member) => (
                    <label
                      key={member.id}
                      className="flex cursor-pointer items-center gap-2 rounded-lg bg-card px-2.5 py-1.5 text-sm"
                    >
                      <input
                        type="checkbox"
                        className="size-4 accent-primary"
                        checked={meeting.participant_ids.includes(member.id)}
                        onChange={() => toggleParticipant(meeting, member.id)}
                      />
                      {member.full_name}
                    </label>
                  ))}
                </div>
              </fieldset>

              <label htmlFor={noteId} className="grid gap-1 text-xs font-semibold text-muted-foreground">
                Not (isteğe bağlı)
                <Textarea
                  id={noteId}
                  value={meeting.notes}
                  maxLength={NOTE_LIMIT}
                  rows={2}
                  onChange={(e) => updateMeeting(meeting.type, { notes: e.target.value })}
                  className="bg-card text-sm"
                />
              </label>
            </section>
          )
        })}

        <div className="grid gap-1.5">
          <label htmlFor="report-live-note" className="text-sm font-semibold">
            Canlı ortam notu (isteğe bağlı)
          </label>
          <Textarea
            id="report-live-note"
            value={liveNote}
            maxLength={LIVE_NOTE_LIMIT}
            rows={3}
            placeholder="Örn. Dosya yükleme canlıda düzeltildi. Boş bırakırsan bu bölüm rapora girmez."
            onChange={(e) => setLiveNote(e.target.value)}
            aria-describedby="report-live-note-count"
          />
          <span id="report-live-note-count" className="justify-self-end text-xs text-muted-foreground">
            {LIVE_NOTE_LIMIT - liveNote.length} karakter kaldı
          </span>
        </div>
      </fieldset>

      {formError && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{formError}</AlertDescription>
        </Alert>
      )}
      {pending && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold text-brand">
          <Loader2Icon className="size-4 animate-spin" />
          Rapor hazırlanıyor, bu 10-30 saniye sürebilir.
        </p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel} disabled={pending}>
          Vazgeç
        </Button>
        <Button type="submit" disabled={pending}>
          {pending ? 'Hazırlanıyor…' : 'Oluştur'}
        </Button>
      </DialogFooter>
    </form>
  )
}
