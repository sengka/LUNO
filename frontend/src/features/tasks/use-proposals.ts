import { useQuery } from '@tanstack/react-query'
import { taskKeys, tasksApi } from './api'

// US-030 / US-031: onay bekleyen ve reddedilen öneriler (sekme sayacı ve öneri listesi ortak kullanır)
export function useProposals(projectId: number) {
  return useQuery({
    queryKey: taskKeys.proposals(projectId),
    queryFn: () => tasksApi.listProposals(projectId),
  })
}
