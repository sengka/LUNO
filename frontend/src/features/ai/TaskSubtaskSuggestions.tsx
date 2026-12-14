import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { SparklesIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { taskKeys, tasksApi } from '@/features/tasks/api'
import type { Task } from '@/features/tasks/types'
import { ApiError } from '@/lib/api'
import { aiApi } from './api'
import { AiError, AiLoading, AiNotice, AiSuggestionCard } from './AiSuggestionCard'
import type { LLMProvider } from './types'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'

interface Draft {
  key: number
  title: string
  editing: boolean
}

// US-052 (alt görev önerisi, sözleşme 13.3) ortak öneri kartıyla (US-026)
// Onaylanan öneri normal alt görev uç noktasıyla (6.10) kaydedilir; LLM hiçbir şey yazmaz (FR-078)
export function TaskSubtaskSuggestions({ task }: { task: Task }) {
  const isProjectAdmin = useIsProjectAdmin(task.project_id)
  const queryClient = useQueryClient()
  const [provider, setProvider] = useState<LLMProvider>('groq')
  const [drafts, setDrafts] = useState<Draft[] | null>(null)

  const suggestion = useMutation({
    mutationFn: () => aiApi.suggestSubtasks(task.id),
    meta: { skipForbiddenToast: true },
    onSuccess: (data) => {
      setProvider(data.provider)
      setDrafts(data.suggestions.map((item, index) => ({ key: index, title: item.title, editing: false })))
    },
  })

  const create = useMutation({
    mutationFn: (draft: Draft) => tasksApi.createSubtask(task.id, { title: draft.title.trim() }),
    onSuccess: (created, draft) => {
      removeDraft(draft.key)
      void queryClient.invalidateQueries({ queryKey: taskKeys.all })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      toast.success(`"${created.title}" alt görevi eklendi.`)
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : 'Alt görev eklenemedi.'),
  })

  function removeDraft(key: number) {
    setDrafts((current) => current?.filter((draft) => draft.key !== key) ?? null)
  }

  const updateDraft = (key: number, change: Partial<Draft>) =>
    setDrafts((current) => current?.map((draft) => (draft.key === key ? { ...draft, ...change } : draft)) ?? null)

  const start = () => {
    setDrafts(null)
    suggestion.mutate()
  }

  // Sözleşme 13.3 (#388): yalnızca proje yöneticisi; alt görevin alt görevi olamaz (6.10)
  if (!isProjectAdmin || task.parent_id !== null) return null

  const showButton = suggestion.isIdle || (suggestion.isSuccess && drafts?.length === 0)

  return (
    <section aria-label="Yapay zekâ alt görev önerisi" className="mt-6 grid gap-3">
      {showButton && (
        <Button variant="outline" className="justify-self-start" onClick={start}>
          <SparklesIcon />
          Yapay zekâdan alt görev öner
        </Button>
      )}

      {suggestion.isPending && <AiLoading />}

      {suggestion.isError && <AiError error={suggestion.error} onRetry={start} />}

      {suggestion.isSuccess && drafts !== null && drafts.length === 0 && suggestion.data.suggestions.length === 0 && (
        <p className="text-sm text-muted-foreground">Bu görev için yeni bir alt görev önerisi bulunamadı.</p>
      )}

      {drafts !== null && drafts.length > 0 && (
        <>
          <AiNotice />
          <ul className="grid gap-3">
            {drafts.map((draft) => {
              const inputId = `subtask-draft-${draft.key}`
              const tooShort = draft.title.trim().length < 2
              return (
                <li key={draft.key}>
                  <AiSuggestionCard
                    title={draft.editing ? 'Alt görevi düzenle' : draft.title}
                    provider={provider}
                    editing={draft.editing}
                    pending={create.isPending && create.variables?.key === draft.key}
                    approveDisabled={tooShort}
                    onApprove={() => create.mutate(draft)}
                    onEdit={() => updateDraft(draft.key, { editing: true })}
                    onReject={() => removeDraft(draft.key)}
                  >
                    {draft.editing && (
                      <div className="grid gap-1">
                        <label htmlFor={inputId} className="sr-only">
                          Alt görev başlığı
                        </label>
                        <Input
                          id={inputId}
                          value={draft.title}
                          maxLength={200}
                          aria-invalid={tooShort}
                          onChange={(event) => updateDraft(draft.key, { title: event.target.value })}
                          autoFocus
                        />
                        {tooShort && (
                          <span role="alert" className="text-xs text-destructive">
                            Başlık en az 2 karakter olmalıdır.
                          </span>
                        )}
                      </div>
                    )}
                  </AiSuggestionCard>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </section>
  )
}
