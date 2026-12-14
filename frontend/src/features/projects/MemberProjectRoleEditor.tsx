import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { ROLE_LABELS, type Role } from '@/types/api'
import { membersApi } from './members-api'
import { PROJECT_ROLES, projectRoleErrorMessage } from './project-roles'
import type { ProjectMember } from './member-types'

// Sözleşme 5.11 (#388): proje yöneticisi üyenin projedeki rolünü değiştirir
export function MemberProjectRoleEditor({ projectId, member }: { projectId: number; member: ProjectMember }) {
  const queryClient = useQueryClient()

  const update = useMutation({
    mutationFn: (projectRole: Role) =>
      membersApi.update(projectId, member.user.id, { project_role: projectRole }),
    meta: { skipForbiddenToast: true },
    onSuccess: (updated) => {
      // Üye listesi ve proje detayı (my_role) birlikte yenilenir: kişi kendi rolünü düşürdüyse düğmeler hemen kapanır
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      toast.success(`${member.user.full_name} artık bu projede ${ROLE_LABELS[updated.project_role]}.`)
    },
    onError: (error) => {
      toast.error(projectRoleErrorMessage(error))
    },
  })

  return (
    <Select
      value={member.project_role}
      onValueChange={(role) => {
        if (role !== member.project_role) update.mutate(role as Role)
      }}
      disabled={update.isPending}
    >
      <SelectTrigger className="w-36" aria-label={`${member.user.full_name} proje rolü`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {PROJECT_ROLES.map((role) => (
          <SelectItem key={role} value={role}>
            {ROLE_LABELS[role]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
