import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'
import { taskKeys, tasksApi } from './api'
import type { Task } from './types'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'

function failureMessage(error: unknown) {
  if (error instanceof ApiError) {
    if (error.code === 'CIRCULAR_DEPENDENCY') return 'Bu bağımlılık döngü oluşturur. Bir görev doğrudan veya dolaylı olarak kendisini bekleyemez.'
    if (error.code === 'DIFFERENT_PROJECT') return 'Bağımlılık yalnızca aynı projedeki görevler arasında kurulabilir.'
    if (error.status === 403) return 'Bağımlılıkları değiştirmek için yönetici ve bu projenin üyesi olmalısın.'
    if (error.status === 404) return 'Görev veya bağımlılık görevi bulunamadı. Listeyi yenileyip tekrar dene.'
    return error.message
  }
  return 'Bağımlılık işlemi tamamlanamadı. Lütfen tekrar dene.'
}

export function TaskDependencies({ task }: { task: Task }) {
  const isProjectAdmin = useIsProjectAdmin(task.project_id)
  const client = useQueryClient()
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [page, setPage] = useState(1)
  const [parent, setParent] = useState<number | null>(null)
  const [selected, setSelected] = useState('')
  useEffect(() => {
    if (search.trim() === term) return
    const timer = setTimeout(() => { setTerm(search.trim()); setPage(1); setSelected('') }, 300)
    return () => clearTimeout(timer)
  }, [search, term])
  const dependencies = useQueries({ queries: task.depends_on.map(id => ({
    queryKey: taskKeys.detail(id), queryFn: () => tasksApi.getDetail(id), retry: false,
  })) })
  const candidates = useQuery({
    queryKey: ['tasks', 'dependency-candidates', task.project_id, term, parent, page],
    queryFn: ({ signal }) => tasksApi.dependencyCandidates(task.project_id, term, parent, page, signal),
    enabled: isProjectAdmin && search.trim() === term,
    retry: false,
  })
  const mutation = useMutation({
    mutationFn: async ({ id, remove }: { id: number; remove: boolean }) => remove
      ? (await tasksApi.removeDependency(task.id, id), null)
      : tasksApi.addDependency(task.id, id),
    meta: { skipForbiddenToast: true },
    onSuccess: async (updated, { id, remove }) => {
      await client.cancelQueries({ queryKey: taskKeys.detail(task.id), exact: true })
      client.setQueryData<Task>(taskKeys.detail(task.id), current => updated ?? (current ? { ...current, depends_on: current.depends_on.filter(value => value !== id) } : current))
      setSelected('')
      await client.invalidateQueries({ queryKey: taskKeys.all })
      toast.success(remove ? 'Bağımlılık kaldırıldı.' : 'Bağımlılık kaydedildi.')
    },
  })
  const available = candidates.data?.items.filter(candidate => candidate.id !== task.id && !task.depends_on.includes(candidate.id)) ?? []
  const chooseParent = (id: number | null) => { setParent(id); setPage(1); setSelected(''); setSearch(''); setTerm(''); mutation.reset() }
  return <section aria-labelledby="task-dependencies-title" className="mt-8 grid gap-4 rounded-xl border p-4">
    <h2 id="task-dependencies-title" className="font-semibold text-primary">Görev bağımlılıkları</h2>
    <p className="text-sm text-muted-foreground">Bu görev, aşağıdaki görevler tamamlanmadan başlayamaz. Oklar önce tamamlanacak görevden bu göreve yönelir.</p>
    {!task.depends_on.length && <p className="text-sm">Bu görevin bağımlılığı yok.</p>}
    <ul className="grid gap-3">
      {task.depends_on.map((id, index) => <li key={id} className="flex flex-wrap items-center gap-2 text-sm">
        <Link className="min-w-0 break-words text-brand underline" to={`/gorevler/${id}`}>#{id} · {dependencies[index].data?.title ?? 'Görev'}</Link>
        {dependencies[index].isPending && <span role="status">Görev yükleniyor…</span>}
        {dependencies[index].isError && <div><p role="alert">Bağımlı görev bilgileri alınamadı.</p><Button variant="outline" onClick={() => void dependencies[index].refetch()}>#{id} bilgisini tekrar yükle</Button></div>}
        {isProjectAdmin && <Button className="ml-auto" size="sm" variant="outline" disabled={mutation.isPending} aria-label={`#${id} bağımlılığını kaldır`} onClick={() => mutation.mutate({ id, remove: true })}>Kaldır</Button>}
      </li>)}
    </ul>
    {!isProjectAdmin ? <p className="text-sm text-muted-foreground">Bağımlılıkları yalnızca proje yöneticileri değiştirebilir.</p> : <>
      <h3 className="text-sm font-medium">Bağımlılık ekle</h3>
      {parent !== null && <div className="flex flex-wrap items-center gap-2"><p>#{parent} alt görevleri</p><Button variant="outline" disabled={mutation.isPending} onClick={() => chooseParent(null)}>Ana görevlere dön</Button></div>}
      <label className="text-sm">Bağımlılık için görev ara<Input type="search" className="mt-1" value={search} disabled={mutation.isPending} placeholder="Aynı projede görev adı…" onChange={event => { setSearch(event.target.value); setSelected(''); mutation.reset() }} /></label>
      {(candidates.isPending || candidates.isFetching || search.trim() !== term) && <p role="status">Görev seçenekleri yükleniyor…</p>}
      {candidates.isError && <div><Alert variant="destructive" role="alert"><AlertDescription>Görev seçenekleri alınamadı.</AlertDescription></Alert><Button variant="outline" onClick={() => void candidates.refetch()}>Seçenekleri tekrar yükle</Button></div>}
      {candidates.isSuccess && !candidates.isFetching && search.trim() === term && <>
        {!available.length && <p className="text-sm">Bu sayfada eklenebilir görev yok. Aramayı değiştir veya diğer sayfaları kontrol et.</p>}
        <fieldset disabled={mutation.isPending} className="grid gap-2"><legend className="mb-2 text-sm font-medium">Önce tamamlanması gereken görev</legend>
          {candidates.data.items.map(candidate => <div key={candidate.id} className="flex flex-wrap items-center gap-2 rounded-lg border p-2 text-sm">
            <label className="flex min-w-0 flex-1 items-center gap-2"><input type="radio" name="dependency-task" value={candidate.id} checked={selected === String(candidate.id)} disabled={candidate.id === task.id || task.depends_on.includes(candidate.id)} onChange={event => { setSelected(event.target.value); mutation.reset() }} /><span className="break-words">#{candidate.id} · {candidate.title}{candidate.id === task.id ? ' (bu görev)' : task.depends_on.includes(candidate.id) ? ' (zaten bağlı)' : ''}</span></label>
            {candidate.subtask_count > 0 && <Button size="sm" variant="ghost" onClick={() => chooseParent(candidate.id)}>#{candidate.id} alt görevleri</Button>}
          </div>)}
        </fieldset>
        {candidates.data.total > candidates.data.limit && <nav aria-label="Bağımlılık seçenek sayfaları" className="flex flex-wrap items-center gap-2 text-sm"><Button variant="outline" disabled={page === 1 || mutation.isPending} onClick={() => { setPage(page - 1); setSelected('') }}>Önceki görevler</Button><span>Sayfa {page} / {Math.ceil(candidates.data.total / candidates.data.limit)}</span><Button variant="outline" disabled={page * candidates.data.limit >= candidates.data.total || mutation.isPending} onClick={() => { setPage(page + 1); setSelected('') }}>Sonraki görevler</Button></nav>}
      </>}
      <Button className="justify-self-start" disabled={!selected || mutation.isPending || candidates.isFetching || search.trim() !== term} onClick={() => mutation.mutate({ id: Number(selected), remove: false })}>{mutation.isPending ? 'Kaydediliyor…' : 'Bağımlılık ekle'}</Button>
    </>}
    {mutation.isError && <Alert variant="destructive" role="alert"><AlertDescription>{failureMessage(mutation.error)}</AlertDescription></Alert>}
  </section>
}
