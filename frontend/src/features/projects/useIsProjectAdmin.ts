import { queryOptions, useQuery } from '@tanstack/react-query'
import { projectsApi } from './api'

// Proje detayının sorgusu tek yerde tanımlı: detay sayfası ve useIsProjectAdmin aynı anahtarı
// kullanır, böylece aynı proje için istek iki kez atılmaz.
export function projectDetailQuery(projectId: number) {
  return queryOptions({
    queryKey: ['projects', 'detail', projectId],
    queryFn: () => projectsApi.getDetail(projectId),
    retry: false,
  })
}

// Giriş yapan kullanıcı bu projenin yöneticisi mi? (#388)
// Yetki sistem rolüne değil projedeki role (my_role) bakar. Proje yüklenene kadar, proje
// bulunamazsa ya da my_role gelmezse false döner: yönetici düğmeleri gizli kalır.
export function useIsProjectAdmin(projectId: number | null | undefined): boolean {
  const valid = typeof projectId === 'number' && Number.isSafeInteger(projectId) && projectId > 0
  const { data } = useQuery({ ...projectDetailQuery(valid ? projectId : 0), enabled: valid })
  return data?.my_role === 'YONETICI'
}
