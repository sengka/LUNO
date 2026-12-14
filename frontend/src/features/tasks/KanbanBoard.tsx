import { Fragment, useState, type ReactNode } from 'react'
import {
  closestCenter,
  DndContext,
  DragOverlay,
  getClientRect,
  KeyboardSensor,
  pointerWithin,
  PointerSensor,
  rectIntersection,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type ClientRect,
  type CollisionDetection,
  type DragEndEvent,
  type DragMoveEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Loader2Icon, PlusIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { cn } from '@/lib/utils'
import { taskKeys, tasksApi } from './api'
import { TaskCard } from './TaskCard'
import { TaskCreateDialog } from './TaskCreateDialog'
import { TASK_STATUS_LABELS, type ActiveTaskStatus, type BoardResponse, type Task } from './types'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'

const COLUMN_DOT: Record<ActiveTaskStatus, string> = {
  TODO: 'bg-slate-400',
  IN_PROGRESS: 'bg-primary',
  REVIEW_TESTING: 'bg-amber-500',
  DONE: 'bg-emerald-500',
}

// Kartın bırakılacağı yer: hedef sütun ve sürüklenen kart çıkarıldıktan sonraki sıra (0 = en üst)
interface DropTarget {
  status: ActiveTaskStatus
  index: number
}

const CARD_PREFIX = 'task-'

// Kartı panoda hedef sütunun istenen sırasına taşır (iyimser güncelleme için).
// Sıralar backend'deki gibi 0'dan başlayarak yeniden numaralanır (sözleşme 6.5).
function moveTask(board: BoardResponse, taskId: number, { status, index }: DropTarget): BoardResponse {
  const task = board.columns.flatMap((column) => column.tasks).find((t) => t.id === taskId)
  if (!task) return board
  return {
    columns: board.columns.map((column) => {
      const tasks = column.tasks.filter((t) => t.id !== taskId)
      if (column.status === status) tasks.splice(index, 0, { ...task, status })
      return { ...column, tasks: tasks.map((t, position) => ({ ...t, position })) }
    }),
  }
}

// İmleç bir kartın üstündeyse o kart; sütunun boş yerindeyse o sütundaki en yakın kart;
// sütunda kart yoksa sütunun kendisi. Klavyeyle taşırken imleç olmadığı için alan kesişimi kullanılır.
const collisionDetection: CollisionDetection = (args) => {
  const hits = pointerWithin(args)
  const card = hits.find((hit) => String(hit.id).startsWith(CARD_PREFIX))
  if (card) return [card]
  const column = hits.find((hit) => !String(hit.id).startsWith(CARD_PREFIX))
  if (column) {
    const cards = args.droppableContainers.filter(
      (container) =>
        String(container.id).startsWith(CARD_PREFIX) &&
        container.data.current?.status === column.id &&
        container.id !== `${CARD_PREFIX}${args.active.id}`,
    )
    return cards.length > 0 ? closestCenter({ ...args, droppableContainers: cards }) : [column]
  }
  return rectIntersection(args)
}

// Sürüklenen kartın ortası, üzerine gelinen kartın ortasının altındaysa kart onun altına yerleşir
function resolveDropTarget(board: BoardResponse | undefined, { active, over }: DragMoveEvent): DropTarget | null {
  if (!board || !over) return null
  const overTask = over.data.current?.task as Task | undefined
  const status = (overTask?.status ?? over.id) as ActiveTaskStatus
  const column = board.columns.find((c) => c.status === status)
  if (!column) return null
  const tasks = column.tasks.filter((t) => t.id !== active.id)
  if (!overTask || overTask.id === active.id) return { status, index: tasks.length }

  const overIndex = tasks.findIndex((t) => t.id === overTask.id)
  if (overIndex === -1) return { status, index: tasks.length }
  const dragged = active.rect.current.translated
  const below = dragged ? dragged.top + dragged.height / 2 > over.rect.top + over.rect.height / 2 : false
  return { status, index: overIndex + (below ? 1 : 0) }
}

// Sürüklenen kartın asıl yeri gizlendiğinde (silüet kalmasın diye) ölçüsü 0 okunur ve
// DragOverlay imlecin soluna kayar. Bu yüzden kartın son görünür ölçüsü hatırlanır.
const lastVisibleRects = new WeakMap<HTMLElement, ClientRect>()
const measuring = {
  draggable: {
    measure: (element: HTMLElement) => {
      const rect = getClientRect(element, { ignoreTransform: true })
      if (rect.width === 0 && rect.height === 0) return lastVisibleRects.get(element) ?? rect
      lastVisibleRects.set(element, rect)
      return rect
    },
  },
}

// US-015 · Mockup: docs/tasarim/04-proje-detay-kanban.png
export function KanbanBoard({ projectId }: { projectId: number }) {
  const isProjectAdmin = useIsProjectAdmin(projectId)
  const queryClient = useQueryClient()
  const boardKey = taskKeys.board(projectId)
  const [activeTask, setActiveTask] = useState<Task | null>(null)
  const [dropTarget, setDropTarget] = useState<DropTarget | null>(null)

  const boardQuery = useQuery({
    queryKey: boardKey,
    queryFn: () => tasksApi.board(projectId),
  })

  // Kart bırakıldığı anda yeni sütuna geçer (handleDragEnd); backend reddederse eski yerine döner (FR-043)
  const moveMutation = useMutation({
    mutationFn: ({ taskId, target }: { taskId: number; target: DropTarget; previous?: BoardResponse }) =>
      tasksApi.updateStatus(taskId, target.status, target.index),
    onError: (error, { previous }) => {
      if (previous) queryClient.setQueryData(boardKey, previous)
      // 403 mesajı ortak uyarıyla gösterilir ("Size atanmamış bir görevin durumunu değiştiremezsiniz.")
      if (!(error instanceof ApiError && error.status === 403)) {
        toast.error(error instanceof ApiError ? error.message : 'Görev taşınamadı. Lütfen tekrar dene.')
      }
    },
    onSuccess: (task) => {
      queryClient.setQueryData(taskKeys.detail(task.id), task)
      void queryClient.invalidateQueries({ queryKey: taskKeys.all, predicate: (query) =>
        !(query.queryKey[1] === 'detail' && query.queryKey[2] === task.id) && query.queryKey[1] !== 'board',
      })
      // Proje ilerleme yüzdesi DONE sayısına göre değişir
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: boardKey }),
  })

  const sensors = useSensors(
    // Birkaç piksel sürüklenmeden taşıma başlamasın: tıklama görev detayını açsın
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor),
  )

  const handleDragStart = ({ active }: DragStartEvent) => {
    setActiveTask((active.data.current?.task as Task | undefined) ?? null)
  }

  // Bırakılacak yer çizgiyle gösterilir; yalnızca değişince güncellenir
  const handleDragMove = (event: DragMoveEvent) => {
    const next = resolveDropTarget(boardQuery.data, event)
    setDropTarget((current) =>
      current?.status === next?.status && current?.index === next?.index ? current : next,
    )
  }

  const resetDrag = () => {
    setActiveTask(null)
    setDropTarget(null)
  }

  const handleDragEnd = (event: DragEndEvent) => {
    resetDrag()
    const task = event.active.data.current?.task as Task | undefined
    const target = resolveDropTarget(boardQuery.data, event)
    if (!task || !target) return
    // Kart aynı sütunda aynı yere bırakıldıysa istek gönderilmez
    if (task.status === target.status) {
      const column = boardQuery.data?.columns.find((c) => c.status === target.status)
      if (column?.tasks.findIndex((t) => t.id === task.id) === target.index) return
    }

    // Panoyu aynı anda güncelle: kart bırakıldığı yerde kalsın, geri sekip tekrar gelmesin.
    // Arka planda süren bir yenileme bu güncellemenin üstüne yazmasın diye önce o iptal edilir.
    void queryClient.cancelQueries({ queryKey: boardKey })
    const previous = queryClient.getQueryData<BoardResponse>(boardKey)
    if (previous) queryClient.setQueryData(boardKey, moveTask(previous, task.id, target))
    moveMutation.mutate({ taskId: task.id, target, previous })
  }

  if (boardQuery.isPending) {
    return (
      <div role="status" className="flex justify-center py-16">
        <Loader2Icon className="size-6 animate-spin text-primary" />
        <span className="sr-only">Kanban panosu yükleniyor…</span>
      </div>
    )
  }

  if (boardQuery.isError) {
    return (
      <div className="grid gap-3">
        <Alert variant="destructive" role="alert">
          <AlertDescription>
            {boardQuery.error instanceof ApiError ? boardQuery.error.message : 'Kanban panosu alınamadı.'}
          </AlertDescription>
        </Alert>
        <Button variant="outline" className="justify-self-start" onClick={() => void boardQuery.refetch()}>
          Tekrar dene
        </Button>
      </div>
    )
  }

  return (
    <DndContext
      sensors={sensors}
      measuring={measuring}
      collisionDetection={collisionDetection}
      onDragStart={handleDragStart}
      onDragMove={handleDragMove}
      onDragOver={handleDragMove}
      onDragEnd={handleDragEnd}
      onDragCancel={resetDrag}
      accessibility={{
        screenReaderInstructions: {
          draggable:
            'Görevi taşımak için boşluk tuşuna bas, ok tuşlarıyla sütunu ve sırayı seç, bırakmak için tekrar boşluğa bas.',
        },
      }}
    >
      {/* Geniş ekranda 4 sütun, dar ekranda yatay kaydırma */}
      <div className="-mx-4 overflow-x-auto px-4 pb-2 sm:mx-0 sm:px-0">
        <div className="grid min-w-[56rem] grid-cols-4 gap-4">
          {boardQuery.data.columns.map((column) => (
            <KanbanColumn
              key={column.status}
              status={column.status}
              count={column.tasks.length}
              action={
                isProjectAdmin && column.status === 'TODO' ? (
                  <TaskCreateDialog
                    projectId={projectId}
                    trigger={
                      <Button variant="ghost" size="icon" className="size-7" aria-label="To Do sütununa görev ekle">
                        <PlusIcon />
                      </Button>
                    }
                  />
                ) : null
              }
            >
              <ColumnCards
                tasks={column.tasks}
                activeId={activeTask?.id ?? null}
                dropIndex={dropTarget?.status === column.status ? dropTarget.index : null}
              />
            </KanbanColumn>
          ))}
        </div>
      </div>

      {/* Bırakma animasyonu kapalı: varsayılan animasyon kartı önce eski yerine kaydırıyordu */}
      <DragOverlay dropAnimation={null}>{activeTask && <TaskCard task={activeTask} dragging />}</DragOverlay>
    </DndContext>
  )
}

function KanbanColumn({
  status,
  count,
  action,
  children,
}: {
  status: ActiveTaskStatus
  count: number
  action: ReactNode
  children: ReactNode
}) {
  const { setNodeRef, isOver } = useDroppable({ id: status })

  return (
    <section aria-label={`${TASK_STATUS_LABELS[status]} sütunu`} className="grid content-start gap-3">
      <header className="flex h-8 items-center gap-2">
        <span className={cn('size-2 rounded-full', COLUMN_DOT[status])} />
        <h3 className="font-semibold">{TASK_STATUS_LABELS[status]}</h3>
        <span className="rounded-full bg-secondary px-2 text-xs font-medium text-secondary-foreground">{count}</span>
        <span className="ml-auto">{action}</span>
      </header>
      <div
        ref={setNodeRef}
        className={cn(
          'grid min-h-32 content-start gap-3 rounded-xl p-1 transition-colors',
          isOver && 'bg-secondary/60 ring-2 ring-primary/40',
        )}
      >
        {children}
      </div>
    </section>
  )
}

// Sütundaki kartlar ve sürüklerken kartın düşeceği yeri gösteren çizgi
function ColumnCards({ tasks, activeId, dropIndex }: { tasks: Task[]; activeId: number | null; dropIndex: number | null }) {
  // Sıra, sürüklenen kart çıkarılmış listeye göre hesaplanır
  const visible = tasks.filter((t) => t.id !== activeId)
  if (tasks.length === 0 && dropIndex === null) {
    return <p className="rounded-xl border border-dashed p-4 text-center text-sm text-muted-foreground">Görev yok</p>
  }
  return (
    <>
      {tasks.map((task) => {
        const index = visible.indexOf(task)
        return (
          <Fragment key={task.id}>
            {index !== -1 && index === dropIndex && <DropLine />}
            <DraggableTask task={task} />
          </Fragment>
        )
      })}
      {dropIndex !== null && dropIndex >= visible.length && <DropLine />}
    </>
  )
}

function DropLine() {
  return <div aria-hidden="true" className="h-1 rounded-full bg-primary" />
}

function DraggableTask({ task }: { task: Task }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: task.id,
    data: { task },
  })
  // Kart aynı zamanda bırakma hedefi: üstüne bırakılan kart onun önüne veya arkasına yerleşir
  const { setNodeRef: setDropRef } = useDroppable({
    id: `${CARD_PREFIX}${task.id}`,
    data: { task, status: task.status },
    disabled: isDragging,
  })

  return (
    <div
      ref={(node) => {
        setNodeRef(node)
        setDropRef(node)
      }}
      {...listeners}
      {...attributes}
      aria-roledescription="sürüklenebilir görev"
      // Sürüklenirken eski yerinde silüet kalmasın; kartın kendisi DragOverlay'de imleçle gider
      className={cn('cursor-grab touch-none', isDragging && 'hidden')}
    >
      <TaskCard task={task} />
    </div>
  )
}
