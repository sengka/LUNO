import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckIcon, Loader2Icon, PencilIcon, XIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'
import { membersApi } from './members-api'
import type { ProjectMember } from './member-types'

// US-029 / FR-023 (sözleşme 5.11): Yönetici proje üyesine teknik rol atar veya günceller
export function MemberTechnicalRoleEditor({ projectId, member }: { projectId: number; member: ProjectMember }) {
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)

  const update = useMutation({
    mutationFn: (technicalRole: string | null) =>
      membersApi.update(projectId, member.user.id, { technical_role: technicalRole }),
    meta: { skipForbiddenToast: true },
    onSuccess: (updated) => {
      setEditing(false)
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['projects', 'members', projectId] })
      toast.success(
        updated.technical_role
          ? `${member.user.full_name} teknik rolü "${updated.technical_role}" olarak kaydedildi.`
          : `${member.user.full_name} teknik rolü kaldırıldı.`,
      )
    },
    onError: (failure) => {
      setError(
        failure instanceof ApiError
          ? (failure.fields?.technical_role ?? failure.message)
          : 'Teknik rol kaydedilemedi. Lütfen tekrar dene.',
      )
    },
  })

  const startEditing = () => {
    setValue(member.technical_role ?? '')
    setError(null)
    setEditing(true)
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = value.trim()
    if (trimmed.length > 100) {
      setError('Teknik rol en fazla 100 karakter olabilir.')
      return
    }
    update.mutate(trimmed === '' ? null : trimmed)
  }

  if (!editing) {
    return (
      <span className="flex items-center gap-1">
        <span>{member.technical_role || 'Belirtilmedi'}</span>
        <Button
          variant="ghost"
          size="icon"
          className="size-7 text-muted-foreground"
          onClick={startEditing}
          aria-label={`${member.user.full_name} teknik rolünü düzenle`}
        >
          <PencilIcon />
        </Button>
      </span>
    )
  }

  const inputId = `tech-role-${member.user.id}`
  return (
    <form onSubmit={handleSubmit} className="grid gap-1" noValidate>
      <span className="flex items-center gap-1">
        <label htmlFor={inputId} className="sr-only">
          {member.user.full_name} teknik rolü
        </label>
        <Input
          id={inputId}
          placeholder="Örn. Frontend Geliştirici"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => event.key === 'Escape' && setEditing(false)}
          aria-invalid={!!error}
          className="h-8 w-44"
          autoFocus
        />
        <Button type="submit" size="icon" className="size-8" disabled={update.isPending} aria-label="Teknik rolü kaydet">
          {update.isPending ? <Loader2Icon className="animate-spin" /> : <CheckIcon />}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="size-8"
          disabled={update.isPending}
          onClick={() => setEditing(false)}
          aria-label="Düzenlemeyi iptal et"
        >
          <XIcon />
        </Button>
      </span>
      {error && (
        <span role="alert" className="text-xs text-destructive">
          {error}
        </span>
      )}
    </form>
  )
}
