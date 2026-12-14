import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarIcon, Loader2Icon, SparklesIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { UserAvatar } from '@/components/UserAvatar'
import { taskKeys, tasksApi } from '@/features/tasks/api'
import { AssigneeSelect } from '@/features/tasks/AssigneeSelect'
import { capacityWarningFrom, type CapacityWarning } from '@/features/tasks/capacity'
import { CapacityWarningDialog } from '@/features/tasks/CapacityWarningDialog'
import { membersApi } from '@/features/projects/members-api'
import { ApiError } from '@/lib/api'
import { aiApi } from './api'
import { AiError, AiLoading, AiNotice, AiSuggestionCard } from './AiSuggestionCard'
import type { ExtractedTask, LLMProvider } from './types'

const TEXT_LIMIT = 5000

interface Draft extends ExtractedTask {
  key: number
  editing: boolean
}

function formatDue(value: string | null) {
  if (!value) return 'Belirlenmedi'
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long' }).format(date)
}

// US-051 · Mockup: docs/tasarim/mockup/ai-oneri-karti.png ("Toplantı notundan görev çıkar")
// LLM yalnızca öneri döndürür (13.2); onaylanan öneri normal görev oluşturma uç noktasıyla (6.2) kaydedilir.
export function MeetingNotesTasks({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient()
  // AssigneeSelect ile aynı anahtar: liste bir kez çekilir
  const members = useQuery({
    queryKey: ['projects', 'members', projectId],
    queryFn: () => membersApi.list(projectId),
  })
  const [text, setText] = useState('')
  const [provider, setProvider] = useState<LLMProvider>('groq')
  const [drafts, setDrafts] = useState<Draft[] | null>(null)
  const [capacity, setCapacity] = useState<{ draft: Draft; warning: CapacityWarning } | null>(null)

  const extract = useMutation({
    mutationFn: () => aiApi.extractTasks(projectId, text.trim()),
    meta: { skipForbiddenToast: true },
    onSuccess: (data) => {
      setProvider(data.provider)
      setDrafts(data.suggestions.map((item, index) => ({ ...item, key: index, editing: false })))
    },
  })

  const removeDraft = (key: number) =>
    setDrafts((current) => current?.filter((draft) => draft.key !== key) ?? null)

  const updateDraft = (key: number, change: Partial<Draft>) =>
    setDrafts((current) => current?.map((draft) => (draft.key === key ? { ...draft, ...change } : draft)) ?? null)

  const create = useMutation({
    mutationFn: ({ draft, confirm = false }: { draft: Draft; confirm?: boolean }) =>
      tasksApi.create(projectId, {
        title: draft.title.trim(),
        description: null,
        start_date: null,
        due_date: draft.due_date,
        assignee_id: draft.assignee_id,
        ...(confirm ? { confirm_over_capacity: true } : {}),
      }),
    onSuccess: (task, { draft }) => {
      setCapacity(null)
      removeDraft(draft.key)
      queryClient.setQueryData(taskKeys.detail(task.id), task)
      void queryClient.invalidateQueries({ queryKey: taskKeys.all })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      toast.success(`"${task.title}" görevi projeye eklendi.`)
    },
    onError: (error, { draft }) => {
      // US-025: kişinin kapasitesi aşılıyorsa uyarı penceresi açılır
      const warning = capacityWarningFrom(error)
      if (warning) {
        setCapacity({ draft, warning })
        return
      }
      setCapacity(null)
      toast.error(error instanceof ApiError ? error.message : 'Görev oluşturulamadı.')
    },
  })

  const memberName = (id: number | null) => members.data?.find((member) => member.user.id === id)?.user

  const submit = () => {
    if (!text.trim() || text.length > TEXT_LIMIT) return
    setDrafts(null)
    extract.mutate()
  }

  return (
    <div className="grid gap-6">
      <AiNotice className="py-3" />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section aria-labelledby="meeting-notes-title" className="grid content-start gap-4 rounded-2xl bg-card shadow-sm p-5">
          <div>
            <h3 id="meeting-notes-title" className="text-lg font-semibold text-brand">
              Toplantı notundan görev çıkar
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">Toplantı notlarını ekle; görev önerilerini inceleyip onayla.</p>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="meeting-notes" className="sr-only">
              Toplantı notları
            </Label>
            <Textarea
              id="meeting-notes"
              rows={10}
              maxLength={TEXT_LIMIT}
              placeholder="Toplantı notlarını buraya yaz…"
              value={text}
              onChange={(event) => setText(event.target.value)}
              disabled={extract.isPending}
            />
            <span className="justify-self-end text-xs text-muted-foreground">
              {text.length} / {TEXT_LIMIT}
            </span>
          </div>
          <Button onClick={submit} disabled={!text.trim() || extract.isPending}>
            {extract.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />}
            Görev öner
          </Button>
          <p className="text-xs text-muted-foreground">Öneriler sağda görünür. Onaylanan görevler projene eklenir.</p>
        </section>

        <section aria-labelledby="meeting-suggestions-title" className="grid content-start gap-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 id="meeting-suggestions-title" className="text-lg font-semibold text-brand">
              Öneriler
            </h3>
            {drafts !== null && drafts.length > 0 && (
              <span className="text-xs text-muted-foreground">{drafts.length} görev önerisi</span>
            )}
          </div>

          {extract.isIdle && (
            <p className="rounded-xl border border-dashed p-6 text-sm text-muted-foreground">
              Toplantı notunu yazıp "Görev öner"e bastığında öneriler burada listelenir.
            </p>
          )}
          {extract.isPending && <AiLoading />}
          {extract.isError && <AiError error={extract.error} onRetry={submit} />}
          {extract.isSuccess && drafts?.length === 0 && (
            <p className="rounded-xl border border-dashed p-6 text-sm text-muted-foreground">
              {extract.data.suggestions.length === 0
                ? 'Bu nottan görev çıkarılamadı. Notu biraz daha ayrıntılı yazmayı dene.'
                : 'Tüm önerileri değerlendirdin.'}
            </p>
          )}

          {drafts !== null && drafts.length > 0 && (
            <ul className="grid gap-3">
              {drafts.map((draft) => {
                const assignee = memberName(draft.assignee_id)
                const needsPerson = draft.assignee_id === null
                const tooShort = draft.title.trim().length < 2
                return (
                  <li key={draft.key}>
                    <AiSuggestionCard
                      title={draft.editing ? 'Öneriyi düzenle' : draft.title}
                      provider={provider}
                      editing={draft.editing}
                      pending={create.isPending && create.variables?.draft.key === draft.key}
                      // Mockup: kişi seçilmeden onaylanamaz
                      approveDisabled={needsPerson || tooShort}
                      onApprove={() => create.mutate({ draft })}
                      onEdit={() => updateDraft(draft.key, { editing: true })}
                      onReject={() => removeDraft(draft.key)}
                    >
                      <div className="grid gap-3">
                        {draft.editing && (
                          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
                            <div className="grid gap-1">
                              <Label htmlFor={`draft-title-${draft.key}`}>Başlık</Label>
                              <Input
                                id={`draft-title-${draft.key}`}
                                value={draft.title}
                                maxLength={200}
                                aria-invalid={tooShort}
                                onChange={(event) => updateDraft(draft.key, { title: event.target.value })}
                              />
                            </div>
                            <div className="grid gap-1">
                              <Label htmlFor={`draft-due-${draft.key}`}>Teslim tarihi</Label>
                              <Input
                                id={`draft-due-${draft.key}`}
                                type="date"
                                value={draft.due_date ?? ''}
                                onChange={(event) => updateDraft(draft.key, { due_date: event.target.value || null })}
                              />
                            </div>
                          </div>
                        )}

                        {needsPerson ? (
                          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                            <span className="font-semibold">Kişi seçilmedi</span>
                            {draft.assignee_name && <span>"{draft.assignee_name}" adlı üye bulunamadı.</span>}
                            <span>· Teslim: {formatDue(draft.due_date)}</span>
                          </p>
                        ) : (
                          !draft.editing && (
                            <p className="flex flex-wrap items-center gap-2 text-sm">
                              {assignee && <UserAvatar user={assignee} className="size-6 text-[10px]" />}
                              <span className="text-foreground">{assignee?.full_name ?? draft.assignee_name}</span>
                              <span className="flex items-center gap-1 text-xs">
                                <CalendarIcon className="size-3.5" />
                                Teslim: {formatDue(draft.due_date)}
                              </span>
                            </p>
                          )
                        )}

                        {(needsPerson || draft.editing) && (
                          <div className="grid gap-1 sm:max-w-sm">
                            <Label htmlFor={`draft-person-${draft.key}`} className={needsPerson ? 'sr-only' : undefined}>
                              Atanan kişi
                            </Label>
                            <AssigneeSelect
                              id={`draft-person-${draft.key}`}
                              projectId={projectId}
                              value={draft.assignee_id}
                              onChange={(assigneeId) => updateDraft(draft.key, { assignee_id: assigneeId })}
                              invalid={needsPerson}
                            />
                          </div>
                        )}
                      </div>
                    </AiSuggestionCard>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>

      <CapacityWarningDialog
        warning={capacity?.warning ?? null}
        taskTitle={capacity?.draft.title ?? ''}
        pending={create.isPending}
        onCancel={() => setCapacity(null)}
        onConfirm={() => capacity && create.mutate({ draft: capacity.draft, confirm: true })}
        onAssignSuggested={(userId) => {
          if (!capacity) return
          const draft = { ...capacity.draft, assignee_id: userId }
          updateDraft(draft.key, { assignee_id: userId })
          create.mutate({ draft })
        }}
      />
    </div>
  )
}
