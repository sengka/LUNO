import { Badge } from '@/components/ui/badge'
import type { Task } from './types'
const labels = {DUSUK:'Düşük',ORTA:'Orta',YUKSEK:'Yüksek'}
// Dolgulu renkler: açık kartta da koyu mor kartta da okunur
const colors = {
 DUSUK:'border-transparent bg-[#E4F5EB] text-[#17643F]',
 ORTA:'border-transparent bg-[#FFF1D6] text-[#7A4E00]',
 YUKSEK:'border-transparent bg-[#FDE4E4] text-[#A0262B]',
}
export function RiskBadge({task}:{task:Pick<Task,'status'|'risk_level'>}) {
 if(task.status==='DONE'||!task.risk_level)return null
 return <Badge variant="outline" className={`font-bold ${colors[task.risk_level]}`}>Risk: {labels[task.risk_level]}</Badge>
}
