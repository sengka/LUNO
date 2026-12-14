import { Outlet, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { Loader2Icon } from 'lucide-react'
import { AccessDenied } from '@/components/AccessDenied'
import { projectDetailQuery } from './useIsProjectAdmin'

// #388: Proje raporları gibi sayfalar sistem rolüne değil, bu projedeki role göre korunur.
// Adres elle açılsa veya sayfa yenilense de proje yöneticisi olmayana veri gösterilmez.
export function ProjectAdminRoute() {
  const { projectId } = useParams()
  const id = Number(projectId)
  const validId = Number.isSafeInteger(id) && id > 0
  const projectQuery = useQuery({ ...projectDetailQuery(id), enabled: validId })

  if (validId && projectQuery.isPending) {
    return (
      <div role="status" className="flex justify-center py-16">
        <Loader2Icon className="size-6 animate-spin text-primary" />
        <span className="sr-only">Proje yetkisi kontrol ediliyor…</span>
      </div>
    )
  }

  if (!validId || projectQuery.data?.my_role !== 'YONETICI') {
    return (
      <AccessDenied
        title="Bu işlem için yetkiniz yok"
        description="Bu sayfa yalnızca projenin yöneticilerine açıktır."
        backTo={validId ? `/projeler/${id}` : '/projeler'}
        backLabel={validId ? 'Projeye dön' : 'Projelerime dön'}
      />
    )
  }

  return <Outlet />
}
