import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useMatch } from 'react-router'
import { useMutation, useQuery } from '@tanstack/react-query'
import { MinusIcon, RotateCcwIcon, SendIcon, XIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { notificationsApi } from '@/features/notifications/api'
import { ApiError } from '@/lib/api'
import { cn } from '@/lib/utils'
import happyMascot from '@/assets/chatbot/luno-mutlu.png'
import thinkingMascot from '@/assets/chatbot/luno-dusunuyor.png'
import sadMascot from '@/assets/chatbot/luno-uzgun.png'
import { aiApi } from './api'
import { ChatActionCard, type ActionState } from './ChatActionCard'
import type { ChatHistoryItem, ProposedAction } from './types'

const MESSAGE_LIMIT = 1000
// Backend modele yalnızca son 10 mesajı verir (sözleşme 13.7)
const HISTORY_SENT = 10
const QUICK_QUESTIONS = ['Bu haftaki görevlerim', 'Gecikmiş görevler', 'Sprint durumu']

interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  time: Date
  // Yanıt alınamadıysa: hata ve tekrar gönderilecek mesaj
  error?: { failure: unknown; retryText: string }
  action?: ProposedAction
  actionState?: ActionState
}

let nextId = 1

// Mesaj oluşturma bileşen dışında: kimlik ve saat yalnızca olay anında üretilir
function createMessage(fields: Omit<ChatMessage, 'id' | 'time'>): ChatMessage {
  return { ...fields, id: nextId++, time: new Date() }
}
const timeFormat = new Intl.DateTimeFormat('tr-TR', { hour: '2-digit', minute: '2-digit' })

function errorKind(failure: unknown) {
  if (failure instanceof ApiError && failure.code === 'RATE_LIMITED') return 'rate'
  if (failure instanceof ApiError && failure.code === 'LLM_UNAVAILABLE') return 'down'
  return 'other'
}

// US-054 · Mockup: docs/tasarim/mockup/ekran-chatbot.png, chatbot-*.png
// Proje verisi hakkında soru sorulur; veri değiştiren öneri yalnızca onaylanırsa uygulanır (FR-086).
export function ProjectChatbot() {
  const routeMatch = useMatch('/projeler/:projectId/*')
  const routeProjectId = Number(routeMatch?.params.projectId)
  const [open, setOpen] = useState(false)
  const [chosenProject, setChosenProject] = useState<number | null>(null)
  // Her projenin sohbeti ayrı tutulur
  const [conversations, setConversations] = useState<Record<number, ChatMessage[]>>({})
  const [draft, setDraft] = useState('')
  const listRef = useRef<HTMLDivElement>(null)

  const projects = useQuery({
    queryKey: ['projects', 'names'],
    queryFn: notificationsApi.projectNames,
    staleTime: 5 * 60 * 1000,
  })
  const projectList = projects.data?.items ?? []

  // Proje sayfasındaysan o proje, değilsen seçtiğin ya da ilk proje
  const projectId =
    Number.isSafeInteger(routeProjectId) && projectList.some((p) => p.id === routeProjectId)
      ? routeProjectId
      : (chosenProject ?? projectList[0]?.id ?? null)
  const messages = projectId === null ? [] : (conversations[projectId] ?? [])
  // #388: görev oluşturma öneri kartı yalnızca bu projenin yöneticisine gösterilir
  const isProjectAdmin = useIsProjectAdmin(projectId)

  const append = (id: number, message: ChatMessage) =>
    setConversations((current) => ({ ...current, [id]: [...(current[id] ?? []), message] }))

  const updateMessage = (id: number, messageId: number, change: Partial<ChatMessage>) =>
    setConversations((current) => ({
      ...current,
      [id]: (current[id] ?? []).map((m) => (m.id === messageId ? { ...m, ...change } : m)),
    }))

  const send = useMutation({
    mutationFn: ({ project, text, history }: { project: number; text: string; history: ChatHistoryItem[] }) =>
      aiApi.chat(project, text, history),
    meta: { skipForbiddenToast: true },
    onSuccess: (data, { project }) =>
      append(project, createMessage({
        role: 'assistant',
        content: data.reply,
        // Sözleşme 13.7 (#388): öneri yalnızca proje yöneticisine gelir; yine de yalnızca ona gösterilir
        ...(isProjectAdmin && data.proposed_action ? { action: data.proposed_action, actionState: 'open' as const } : {}),
      })),
    onError: (failure, { project, text }) =>
      append(project, createMessage({ role: 'assistant', content: '', error: { failure, retryText: text } })),
  })

  // Yeni mesajda en alta kaydır
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages.length, send.isPending, open])

  if (projects.isSuccess && projectList.length === 0) return null

  const submit = (text: string) => {
    const message = text.trim()
    if (!message || message.length > MESSAGE_LIMIT || projectId === null || send.isPending) return
    // Hatalı yanıtlar geçmişe gönderilmez
    const history = messages
      .filter((m) => !m.error)
      .slice(-HISTORY_SENT)
      .map((m) => ({ role: m.role, content: m.content }))
    append(projectId, createMessage({ role: 'user', content: message }))
    setDraft('')
    send.mutate({ project: projectId, text: message, history })
  }

  // Hata balonu kaldırılır, aynı soru yeniden gönderilir (kullanıcı mesajı tekrar eklenmez)
  const retry = (errorId: number, text: string) => {
    if (projectId === null || send.isPending) return
    const remaining = messages.filter((m) => m.id !== errorId)
    const history = remaining
      .slice(0, -1)
      .filter((m) => !m.error)
      .slice(-HISTORY_SENT)
      .map((m) => ({ role: m.role, content: m.content }))
    setConversations((current) => ({ ...current, [projectId]: remaining }))
    send.mutate({ project: projectId, text, history })
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    submit(draft)
  }

  const lastError = messages.at(-1)?.error
  const mascot = send.isPending ? thinkingMascot : lastError && errorKind(lastError.failure) === 'down' ? sadMascot : happyMascot

  const closeAndClear = () => {
    setOpen(false)
    if (projectId !== null) setConversations((current) => ({ ...current, [projectId]: [] }))
  }

  return (
    <>
      {open && (
        <section
          role="dialog"
          aria-label="Luno proje asistanı"
          className="fixed right-4 bottom-28 z-40 flex h-[min(620px,calc(100dvh-9rem))] w-[min(380px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl bg-card shadow-sm shadow-xl"
        >
          <header className="flex items-center gap-3 border-b px-4 py-3">
            <img src={mascot} alt="" className="size-13 rounded-full bg-secondary object-contain p-0.5" />
            <div className="min-w-0 flex-1">
              <h2 className="font-semibold">Luno – Proje Asistanı</h2>
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
                {send.isPending ? 'Yazıyor…' : 'Çevrimiçi'}
              </p>
            </div>
            <Button variant="secondary" size="icon" className="size-8" onClick={() => setOpen(false)} aria-label="Küçült">
              <MinusIcon />
            </Button>
            <Button variant="secondary" size="icon" className="size-8" onClick={closeAndClear} aria-label="Sohbeti kapat ve temizle">
              <XIcon />
            </Button>
          </header>

          {/* Proje sayfasında değilsen hangi proje hakkında konuşulacağı seçilir */}
          {!routeMatch && projectList.length > 1 && projectId !== null && (
            <div className="border-b px-4 py-2">
              <Select value={String(projectId)} onValueChange={(value) => setChosenProject(Number(value))}>
                <SelectTrigger className="h-8 w-full text-xs" aria-label="Sohbet edilecek proje">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {projectList.map((project) => (
                    <SelectItem key={project.id} value={String(project.id)}>
                      {project.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          <div ref={listRef} className="flex-1 overflow-y-auto bg-secondary/40 px-4 py-4" aria-live="polite">
            {messages.length === 0 ? (
              <div className="grid h-full place-content-center justify-items-center gap-2 text-center">
                <img src={happyMascot} alt="" className="size-40 rounded-full bg-background/70 object-contain p-2" />
                <p className="mt-2 text-xs font-semibold tracking-widest text-brand uppercase">Proje asistanın</p>
                <p className="text-xl font-bold">Merhaba, ben Luno!</p>
                <p className="max-w-64 text-sm text-muted-foreground">
                  Görevlerin, gecikmeler ve sprint planın hakkında bana soru sorabilirsin.
                </p>
              </div>
            ) : (
              <ol className="grid gap-4">
                <li className="text-center text-xs font-medium text-muted-foreground">BUGÜN</li>
                {messages.map((message) => (
                  <li key={message.id}>
                    {message.role === 'user' ? (
                      <div className="grid justify-items-end gap-1">
                        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground">
                          {message.content}
                        </p>
                        <time className="text-[11px] text-muted-foreground">{timeFormat.format(message.time)}</time>
                      </div>
                    ) : (
                      <div className="flex items-start gap-2">
                        <img
                          src={message.error && errorKind(message.error.failure) === 'down' ? sadMascot : happyMascot}
                          alt=""
                          className="size-16 shrink-0 object-contain"
                        />
                        {message.error ? (
                          <ChatError
                            failure={message.error.failure}
                            onRetry={() => retry(message.id, message.error!.retryText)}
                            disabled={send.isPending}
                          />
                        ) : (
                          <div className="max-w-[85%] rounded-2xl rounded-tl-md border bg-card px-4 py-2.5 text-sm">
                            <p className="whitespace-pre-wrap">{message.content}</p>
                            {message.action && projectId !== null && (
                              <ChatActionCard
                                action={message.action}
                                projectId={projectId}
                                state={message.actionState ?? 'open'}
                                onStateChange={(state) => updateMessage(projectId, message.id, { actionState: state })}
                              />
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </li>
                ))}
                {send.isPending && (
                  <li className="flex items-start gap-2" role="status">
                    <img src={thinkingMascot} alt="" className="size-16 shrink-0 object-contain" />
                    <div className="rounded-2xl rounded-tl-md border bg-card px-4 py-2.5">
                      <p className="text-sm font-medium">Luno yanıt hazırlıyor</p>
                      <span className="mt-2 flex gap-1.5" aria-hidden="true">
                        {[0, 150, 300].map((delay) => (
                          <span
                            key={delay}
                            className="size-1.5 animate-bounce rounded-full bg-primary"
                            style={{ animationDelay: `${delay}ms` }}
                          />
                        ))}
                      </span>
                    </div>
                  </li>
                )}
              </ol>
            )}
          </div>

          <div className="grid gap-2 border-t px-3 py-3">
            <div className="flex gap-2 overflow-x-auto pb-1">
              {QUICK_QUESTIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  disabled={send.isPending}
                  onClick={() => submit(question)}
                  className="shrink-0 rounded-full border border-primary/20 bg-secondary px-3 py-1 text-xs font-medium text-secondary-foreground transition-colors hover:border-primary disabled:opacity-50"
                >
                  {question}
                </button>
              ))}
            </div>
            <form onSubmit={handleSubmit} className="flex items-center gap-2">
              <label htmlFor="chatbot-message" className="sr-only">
                Luno'ya mesaj
              </label>
              <input
                id="chatbot-message"
                value={draft}
                maxLength={MESSAGE_LIMIT}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="Luno'ya bir mesaj yaz…"
                autoComplete="off"
                className="h-10 min-w-0 flex-1 rounded-xl border bg-secondary/40 px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <Button type="submit" size="icon" className="size-10 rounded-xl" disabled={!draft.trim() || send.isPending} aria-label="Gönder">
                <SendIcon />
              </Button>
            </form>
            {draft.length > MESSAGE_LIMIT - 100 && (
              <span className="justify-self-end text-[11px] text-muted-foreground">
                {draft.length} / {MESSAGE_LIMIT}
              </span>
            )}
          </div>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? 'Proje asistanını gizle' : 'Proje asistanını aç'}
        aria-expanded={open}
        className={cn(
          'fixed right-4 bottom-4 z-40 grid size-20 place-items-center rounded-full border bg-card shadow-lg transition-transform hover:scale-105',
          open && 'ring-2 ring-primary/40',
        )}
      >
        <img src={send.isPending ? thinkingMascot : happyMascot} alt="" className="size-[68px] object-contain" />
      </button>
    </>
  )
}

// Mockup: chatbot-hata.png. 429'da bekleme uyarısı, 503'te servis kapalı mesajı (sözleşme 13.1)
function ChatError({ failure, onRetry, disabled }: { failure: unknown; onRetry: () => void; disabled: boolean }) {
  const kind = errorKind(failure)
  if (kind === 'rate') {
    return (
      <p role="alert" className="max-w-[85%] rounded-2xl rounded-tl-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-800">
        Çok fazla istek gönderdin, lütfen biraz bekle.
      </p>
    )
  }
  return (
    <div role="alert" className="grid max-w-[85%] gap-2 rounded-2xl rounded-tl-md border border-destructive/20 bg-destructive/5 px-4 py-3 text-sm">
      <p className="font-semibold text-destructive">
        {kind === 'down' ? 'Yapay zekâ şu an kullanılamıyor' : 'Yanıt alınamadı'}
      </p>
      <p className="text-muted-foreground">
        {kind === 'down'
          ? 'Luno biraz dinleniyor. Birazdan tekrar deneyebilirsin.'
          : failure instanceof ApiError && failure.status < 500
            ? failure.message
            : 'Bir sorun oluştu. Tekrar deneyebilirsin.'}
      </p>
      <Button size="sm" variant="outline" className="justify-self-start" disabled={disabled} onClick={onRetry}>
        <RotateCcwIcon />
        Tekrar dene
      </Button>
    </div>
  )
}
