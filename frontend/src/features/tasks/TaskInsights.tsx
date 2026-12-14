import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, ApiError } from '@/lib/api'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TimelineError } from '@/features/projects/TimelineFeedback'
import { RiskBadge } from './RiskBadge'
import type { Task } from './types'
const dueFormat=new Intl.DateTimeFormat('tr-TR',{day:'numeric',month:'short'})
const formatDue=(value:string|null)=>value?dueFormat.format(new Date(`${value}T00:00:00`)):'Tarihsiz'
export function TaskInsights({projectId}:{projectId?:number}) {
 const [level,setLevel]=useState('ORTA')
 const q=useQuery({queryKey:['tasks',projectId?'risks':'today',projectId,level],queryFn:()=>api.get<Task[]>(projectId?`/projects/${projectId}/risks?level=${level}`:'/me/today'),retry:false})
 const dark=!projectId
 return <section className={dark?"grid gap-4 rounded-2xl bg-sidebar p-5 text-white shadow-sm":"grid gap-4 rounded-2xl bg-card shadow-sm p-5"}><h2 className={dark?"text-xl font-semibold text-white":"text-xl font-semibold text-brand"}>{projectId?'Riskli görevler':'Bugün ne yapmalıyım?'}</h2>{projectId?<label>En düşük risk seviyesi <select className="rounded border p-2" value={level} onChange={e=>setLevel(e.target.value)}><option value="DUSUK">Düşük ve üstü</option><option value="ORTA">Orta ve üstü</option><option value="YUKSEK">Yüksek</option></select></label>:<p className="text-sm text-sidebar-foreground">Sana atanan, teslimine 3 gün veya daha az kalan ya da süresi geçen görevler. Sıralama: teslim tarihi, ardından öncelik.</p>}{q.isPending&&<p role="status">Görevler yükleniyor…</p>}{q.isError&&(q.error instanceof ApiError && q.error.status===404 && !projectId ? <Alert variant="destructive" role="alert"><AlertDescription>Bugün görevleri servisi kullanılamıyor. Görevler alınamadı.</AlertDescription><Button variant="outline" onClick={()=>void q.refetch()}>Tekrar dene</Button></Alert> : <TimelineError error={q.error} fetching={q.isFetching} retry={()=>void q.refetch()}/>)}{q.isSuccess&&<>{!q.data.filter(t=>t.status!=='DONE').length&&<p>{projectId?'Bu seviyede riskli görev bulunmuyor.':'Bugün için acil görevin yok.'}</p>}<ul className="grid gap-3">{q.data.filter(t=>t.status!=='DONE').map(t=><li key={t.id}><Link to={`/gorevler/${t.id}`} className={dark?"flex flex-wrap items-center justify-between gap-3 rounded-xl bg-sidebar-accent p-3 hover:bg-sidebar-accent/80":"flex flex-wrap items-center justify-between gap-3 rounded-xl bg-secondary/60 p-3 hover:bg-secondary"}><span className="font-bold">{t.title}</span><time dateTime={t.due_date??undefined} className={dark?"text-sm text-sidebar-foreground":"text-sm text-muted-foreground"}>{formatDue(t.due_date)}</time><RiskBadge task={t}/></Link></li>)}</ul></>}</section>
}
