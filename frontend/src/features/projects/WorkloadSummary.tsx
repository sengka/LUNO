import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { TimelineError } from './TimelineFeedback'
import { CapacityValue } from './CapacityValue'
interface Workload {
  members: {
    user: { id: number; full_name: string }
    open_points: number
    capacity_points: number | null
    is_over_capacity: boolean
  }[]
}

export function WorkloadSummary({ projectId }: { projectId: number }) {
  // Ortak görev mutasyonları bu anahtarı da geçersiz kılar.
  const query = useQuery({
    queryKey: ['tasks', 'workload', projectId],
    queryFn: () => api.get<Workload>(`/projects/${projectId}/workload`),
    retry: false,
  })

  return <section aria-labelledby="workload-title" className="grid gap-3 rounded-2xl bg-card shadow-sm p-5">
    <h2 id="workload-title" className="text-xl font-semibold text-brand">Proje iş yükü</h2>
    {query.isPending && <p role="status">İş yükü yükleniyor…</p>}
    {query.isError && <TimelineError error={query.error} fetching={query.isFetching} retry={() => void query.refetch()} />}
    {query.isSuccess && <>
      {!query.data.members.length && <p>İş yükü gösterilecek üye yok.</p>}
      <ul className="grid gap-3">
        {query.data.members.map(member => <li key={member.user.id} className="flex flex-wrap justify-between gap-2 border-b py-2">
          <span className="min-w-0 break-words">{member.user.full_name}</span>
          <span>{member.open_points} açık efor · <CapacityValue points={member.capacity_points} /></span>
          {member.capacity_points !== null && member.is_over_capacity && <strong className="text-destructive">Kapasite aşıldı</strong>}
        </li>)}
      </ul>
    </>}
  </section>
}
