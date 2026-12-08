import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { surveillanceApi } from '../../lib/api';
import { useToast } from '../../context/ToastContext';
import { VideoEvent } from '../../types';
import { extractApiError } from './surveillanceLabels';
import { VideoEventDetailDrawer } from './VideoEventDetailDrawer';

interface LinkedVideoDrawerProps {
  event: VideoEvent | null;
  onClose: () => void;
  onEventUpdated: (updated: VideoEvent) => void;
}

export const LinkedVideoDrawer: React.FC<LinkedVideoDrawerProps> = ({
  event,
  onClose,
  onEventUpdated,
}) => {
  const queryClient = useQueryClient();
  const { success, error: toastError } = useToast();

  const invalidateLinkedQueries = (updatedId: string) => {
    queryClient.invalidateQueries({ queryKey: ['surveillance-events'] });
    queryClient.invalidateQueries({ queryKey: ['surveillance-lookup'] });
    queryClient.invalidateQueries({ queryKey: ['clip-playback-token', updatedId] });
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
      invalidateLinkedQueries(updated.id);
      success('Décision de revue enregistrée.');
      onEventUpdated(updated);
    },
    onError: (err) => {
      toastError(extractApiError(err, 'Erreur lors de la mise à jour du statut.'));
    },
  });

  const uploadClipMutation = useMutation({
    mutationFn: ({ eventId, file }: { eventId: string; file: File }) =>
      surveillanceApi.uploadTestClip(eventId, file),
    onSuccess: (updated) => {
      invalidateLinkedQueries(updated.id);
      success('Clip MP4 importé.');
      onEventUpdated(updated);
    },
    onError: (err) => {
      toastError(extractApiError(err, 'Erreur lors de l’import du clip MP4.'));
    },
  });

  return (
    <VideoEventDetailDrawer
      event={event}
      onClose={onClose}
      onReview={(eventId, decision, reviewNotes) =>
        reviewMutation.mutate({ eventId, decision, reviewNotes })
      }
      onUploadTestClip={(eventId, file) => uploadClipMutation.mutate({ eventId, file })}
      isReviewing={reviewMutation.isPending}
      isUploading={uploadClipMutation.isPending}
    />
  );
};
