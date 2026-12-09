import { useEffect, useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { surveillanceApi } from '../../lib/api';
import { useToast } from '../../context/ToastContext';
import { useTenantContextKey, useTenantStore } from '../../stores/tenantStore';
import { PaginatedResponse, SurveillanceSummary, VideoEvent } from '../../types';
import { extractApiError } from './surveillanceLabels';

interface UseSurveillanceAlertsOptions {
  onEventUpdated?: (updated: VideoEvent) => void;
}

const DEFAULT_PAGE_LIMIT = 20;

export function useSurveillanceAlerts(options?: UseSurveillanceAlertsOptions) {
  const queryClient = useQueryClient();
  const { currentMagasin, isConsolidatedView } = useTenantStore();
  const [boutiqueKey, magasinKey] = useTenantContextKey();
  const { success, error: toastError } = useToast();

  const [reviewStatus, setReviewStatus] = useState<string>('');
  const [eventType, setEventType] = useState<string>('');
  const [cameraId, setCameraId] = useState<string>('');
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(DEFAULT_PAGE_LIMIT);

  useEffect(() => {
    setPage(1);
  }, [boutiqueKey, magasinKey, reviewStatus, eventType, cameraId]);

  const activeMagasinId = !isConsolidatedView && currentMagasin ? currentMagasin.id : undefined;

  const eventsQuery = useQuery<PaginatedResponse<VideoEvent, SurveillanceSummary>>({
    queryKey: [
      'surveillance-events',
      boutiqueKey,
      magasinKey,
      reviewStatus,
      eventType,
      cameraId,
      page,
      limit,
    ],
    queryFn: () =>
      surveillanceApi.getEvents({
        magasin_id: activeMagasinId,
        camera_id: cameraId || undefined,
        review_status: reviewStatus || undefined,
        event_type: eventType || undefined,
        page,
        limit,
      }),
    placeholderData: keepPreviousData,
  });

  const invalidateAlerts = () => {
    queryClient.invalidateQueries({ queryKey: ['surveillance-events'] });
    queryClient.invalidateQueries({ queryKey: ['surveillance-lookup'] });
  };

  const reviewMutation = useMutation({
    mutationFn: ({
      eventId,
      decision,
      reviewNotes,
    }: {
      eventId: string;
      decision: 'confirmed' | 'false_positive';
      reviewNotes?: string;
    }) =>
      surveillanceApi.reviewEvent(eventId, {
        review_status: decision,
        review_notes: reviewNotes,
      }),
    onSuccess: (updated) => {
      invalidateAlerts();
      success('Décision de revue enregistrée.');
      options?.onEventUpdated?.(updated);
    },
    onError: (err) => {
      toastError(extractApiError(err, 'Erreur lors de la mise à jour du statut.'));
    },
  });

  const uploadClipMutation = useMutation({
    mutationFn: ({ eventId, file }: { eventId: string; file: File }) =>
      surveillanceApi.uploadTestClip(eventId, file),
    onSuccess: (updated) => {
      invalidateAlerts();
      queryClient.invalidateQueries({ queryKey: ['clip-playback-token', updated.id] });
      success('Clip MP4 importé.');
      options?.onEventUpdated?.(updated);
    },
    onError: (err) => {
      toastError(extractApiError(err, 'Erreur lors de l’import du clip MP4.'));
    },
  });

  return {
    events: eventsQuery.data?.items ?? [],
    total: eventsQuery.data?.total ?? 0,
    pages: eventsQuery.data?.pages ?? 1,
    summary: eventsQuery.data?.summary ?? { total: 0, pending: 0, confirmed: 0, false_positive: 0 },
    isLoading: eventsQuery.isLoading,
    isFetching: eventsQuery.isFetching,
    reviewStatus,
    setReviewStatus,
    eventType,
    setEventType,
    cameraId,
    setCameraId,
    page,
    setPage,
    limit,
    setLimit,
    reviewMutation,
    uploadClipMutation,
  };
}
