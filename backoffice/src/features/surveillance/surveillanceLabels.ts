import { ClipStatus, VideoEventReviewStatus } from '../../types';

export const MANAGER_ROLES = ['owner', 'store_admin', 'manager', 'merchant'];

export const EVENT_TYPE_LABELS: Record<string, string> = {
  sale_refund: 'Remboursement vente',
  sale_discount_high: 'Remise élevée',
  cash_discrepancy: 'Écart de caisse',
  decaissement: 'Décaissement',
  suspicious_gesture: 'Geste suspect',
  drawer_open: 'Ouverture tiroir',
  manual_incident: 'Incident manuel',
};

export const REVIEW_STATUS_META: Record<
  VideoEventReviewStatus,
  { label: string; badgeClass: string }
> = {
  pending: { label: 'En attente', badgeClass: 'badge-toc-warning' },
  confirmed: { label: 'Confirmé', badgeClass: 'badge-toc-danger' },
  false_positive: { label: 'Faux positif', badgeClass: 'badge-toc-success' },
};

export const SEVERITY_META: Record<string, { label: string; badgeClass: string }> = {
  high: { label: 'Critique', badgeClass: 'badge-toc-danger' },
  medium: { label: 'Moyenne', badgeClass: 'badge-toc-warning' },
  low: { label: 'Faible', badgeClass: 'badge-toc-primary' },
};

export const CLIP_STATUS_LABELS: Record<ClipStatus, string> = {
  local_only: 'Clip conservé localement sur le boîtier.',
  requested: 'Clip en attente de récupération par le boîtier local.',
  uploading: 'Envoi du clip vidéo en cours...',
  ready: 'Clip vidéo prêt à la lecture.',
  expired: 'Clip vidéo expiré.',
  failed: 'Échec de récupération du clip vidéo par le boîtier local.',
};

export function formatClipStatusShort(clipStatus: ClipStatus): string {
  if (clipStatus === 'ready') return 'Clip prêt';
  if (clipStatus === 'failed') return 'Clip indisponible';
  if (clipStatus === 'expired') return 'Clip expiré';
  if (clipStatus === 'uploading') return 'Envoi du clip...';
  return 'Clip en attente';
}

export function formatEventType(eventType: string): string {
  return EVENT_TYPE_LABELS[eventType] || eventType;
}

export function formatConfidencePercent(confidence?: number | null): string | null {
  if (confidence === null || confidence === undefined || Number.isNaN(confidence)) {
    return null;
  }
  const normalized = confidence <= 1 ? confidence * 100 : confidence;
  return `${Math.round(normalized)} %`;
}

export function extractApiError(err: unknown, fallback: string): string {
  const e = err as { response?: { data?: { detail?: string } } };
  return e?.response?.data?.detail || fallback;
}
