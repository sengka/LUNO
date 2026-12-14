import { useQuery, useQueryClient } from '@tanstack/react-query'
import { FolderOpenIcon, Loader2Icon } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { fileKeys, filesApi } from './api'
import { FileRow } from './FileRow'
import { FileUploadZone } from './FileUploadZone'
import type { ProjectFile } from './types'

// Projenin "Dosyalar" sekmesi: göreve bağlı olmayan belgeler (ör. Word'de düzenlenip geri yüklenen
// sprint raporları) ve görevlere eklenmiş dosyalar. Backend zaten destekliyor (sözleşme 8.1 – 8.4).
export function ProjectFiles({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient()
  const filesQuery = useQuery({
    queryKey: fileKeys.project(projectId),
    queryFn: () => filesApi.listForProject(projectId),
    retry: false,
  })

  const files = filesQuery.data?.items ?? []
  const projectDocs = files.filter((f) => f.task_id === null)
  const taskFiles = files.filter((f) => f.task_id !== null)

  // Görev detayındaki dosya listesi ve sayıları da güncellensin
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['files'] })

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section aria-labelledby="project-docs-title" className="grid content-start gap-4 rounded-2xl bg-card p-5 shadow-sm sm:p-6 lg:col-span-2">
        <div>
          <h2 id="project-docs-title" className="flex items-center gap-2 text-lg font-semibold text-brand">
            Proje belgeleri
            <span className="rounded-full bg-secondary px-2 text-sm font-medium text-secondary-foreground">
              {projectDocs.length}
            </span>
          </h2>
          <p className="text-sm text-muted-foreground">
            Sprint raporları gibi belgeleri Word'de düzenledikten sonra buraya yükleyebilirsin.
          </p>
        </div>

        <FileList query={filesQuery} files={projectDocs} empty="Henüz proje belgesi yok." onDeleted={refresh} />

        {/* US-018: projenin her üyesi dosya yükleyebilir; görev seçilmediği için dosya projeye ait olur */}
        <FileUploadZone projectId={projectId} taskId={null} onUploaded={refresh} />
      </section>

      <section aria-labelledby="task-files-all-title" className="grid content-start gap-4 rounded-2xl bg-card p-5 shadow-sm sm:p-6">
        <div>
          <h2 id="task-files-all-title" className="flex items-center gap-2 text-lg font-semibold text-brand">
            Görev dosyaları
            <span className="rounded-full bg-secondary px-2 text-sm font-medium text-secondary-foreground">
              {taskFiles.length}
            </span>
          </h2>
          <p className="text-sm text-muted-foreground">Görevlere eklenmiş dosyalar; görev detayında da görünür.</p>
        </div>
        <FileList query={filesQuery} files={taskFiles} empty="Görevlere eklenmiş dosya yok." onDeleted={refresh} />
      </section>
    </div>
  )
}

interface FileListProps {
  query: { isPending: boolean; isError: boolean; error: unknown; refetch: () => unknown }
  files: ProjectFile[]
  empty: string
  onDeleted: () => void
}

function FileList({ query, files, empty, onDeleted }: FileListProps) {
  if (query.isPending) {
    return (
      <div role="status" className="flex justify-center py-4">
        <Loader2Icon className="size-5 animate-spin text-primary" />
        <span className="sr-only">Dosyalar yükleniyor…</span>
      </div>
    )
  }
  if (query.isError) {
    return (
      <div className="grid gap-3">
        <Alert variant="destructive" role="alert">
          <AlertDescription>{query.error instanceof ApiError ? query.error.message : 'Dosyalar alınamadı.'}</AlertDescription>
        </Alert>
        <Button variant="outline" className="justify-self-start" onClick={() => void query.refetch()}>
          Tekrar dene
        </Button>
      </div>
    )
  }
  if (files.length === 0) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <FolderOpenIcon className="size-4" />
        {empty}
      </p>
    )
  }
  return (
    <ul className="grid gap-2">
      {files.map((file) => (
        <FileRow key={file.id} file={file} onDeleted={onDeleted} />
      ))}
    </ul>
  )
}
