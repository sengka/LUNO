import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'

export function ReportDownloads({ projectId, report, filters, disabled = false }: {
  projectId: number
  report: 'MEMBERS' | 'PERIOD'
  filters: { sprint_id?: string; period?: string; date?: string }
  disabled?: boolean
}) {
  const busy = useRef(false)
  const [pending, setPending] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  async function download(format: 'PDF' | 'XLSX') {
    if (busy.current || disabled) return
    busy.current = true
    setPending(format)
    setError(null)
    const params = new URLSearchParams({ report, format })
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value) })
    try {
      await api.download(`/projects/${projectId}/reports/export?${params}`, `luno-${report.toLowerCase()}.${format === 'PDF' ? 'pdf' : 'xlsx'}`, {
        contentType: format === 'PDF' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        extension: format === 'PDF' ? 'pdf' : 'xlsx',
      })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Rapor indirilemedi. Lütfen tekrar dene.')
    } finally {
      busy.current = false
      setPending(null)
    }
  }
  return <div className="grid gap-2">
    <div className="flex flex-wrap gap-2" aria-label={report === 'MEMBERS' ? 'Kişi bazlı raporu indir' : 'Dönemsel raporu indir'}>
      <Button variant="outline" disabled={disabled || pending !== null} onClick={() => void download('PDF')}>{pending === 'PDF' ? 'PDF indiriliyor…' : 'PDF indir'}</Button>
      <Button variant="outline" disabled={disabled || pending !== null} onClick={() => void download('XLSX')}>{pending === 'XLSX' ? 'Excel indiriliyor…' : 'Excel indir'}</Button>
    </div>
    {pending && <p role="status">Rapor hazırlanıyor, lütfen bekle.</p>}
    {error && <p role="alert" className="text-sm text-destructive">{error} İndirmek için yeniden PDF veya Excel düğmesine basabilirsin.</p>}
  </div>
}
