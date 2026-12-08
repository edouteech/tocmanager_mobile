import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { surveillanceApi } from '../../lib/api';
import { useAuthStore } from '../../stores/authStore';
import { useTenantContextKey } from '../../stores/tenantStore';
import { VideoEvent, VideoEventLookupMap } from '../../types';
import { MANAGER_ROLES } from './surveillanceLabels';

interface UseLinkedVideoEventsParams {
  venteSyncIds?: string[];
  cashSessionIds?: string[];
  decaissementSyncIds?: string[];
}

function normalizeIds(ids?: string[]): string[] {
  if (!ids || ids.length === 0) return [];
  return Array.from(new Set(ids.filter(Boolean))).sort();
}

export function useLinkedVideoEvents({
  venteSyncIds,
  cashSessionIds,
  decaissementSyncIds,
}: UseLinkedVideoEventsParams) {
  const user = useAuthStore((s) => s.user);
  const [boutiqueKey, magasinKey] = useTenantContextKey();

  const canViewSurveillance = Boolean(user && MANAGER_ROLES.includes(user.role));

  const sortedVentes = useMemo(() => normalizeIds(venteSyncIds), [venteSyncIds]);
  const sortedCashSessions = useMemo(() => normalizeIds(cashSessionIds), [cashSessionIds]);
  const sortedDecaissements = useMemo(
    () => normalizeIds(decaissementSyncIds),
    [decaissementSyncIds]
  );

  const hasTargets =
    sortedVentes.length > 0 || sortedCashSessions.length > 0 || sortedDecaissements.length > 0;

  const lookupQuery = useQuery<VideoEventLookupMap>({
    queryKey: [
      'surveillance-lookup',
      boutiqueKey,
      magasinKey,
      sortedVentes.join(','),
      sortedCashSessions.join(','),
      sortedDecaissements.join(','),
    ],
    queryFn: () =>
      surveillanceApi.lookupEvents({
        vente_sync_ids: sortedVentes.length > 0 ? sortedVentes : undefined,
        cash_session_ids: sortedCashSessions.length > 0 ? sortedCashSessions : undefined,
        decaissement_sync_ids:
          sortedDecaissements.length > 0 ? sortedDecaissements : undefined,
      }),
    enabled: canViewSurveillance && hasTargets,
    staleTime: 30_000,
  });

  const emptyVentes: Record<string, VideoEvent> = {};
  const emptySessions: Record<string, VideoEvent> = {};
  const emptyDecaissements: Record<string, VideoEvent> = {};

  return {
    canViewSurveillance,
    ventesMap: lookupQuery.data?.ventes ?? emptyVentes,
    cashSessionsMap: lookupQuery.data?.cash_sessions ?? emptySessions,
    decaissementsMap: lookupQuery.data?.decaissements ?? emptyDecaissements,
    isLoading: lookupQuery.isLoading,
  };
}
