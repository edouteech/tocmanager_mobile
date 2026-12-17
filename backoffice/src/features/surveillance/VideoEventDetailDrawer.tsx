import React, { useEffect, useState } from 'react';
import { CheckCircle2, Sparkles, XCircle } from 'lucide-react';
import { Drawer } from '../../components/common/Drawer';
import { formatDateTime } from '../../lib/formatters';
import { VideoEvent } from '../../types';
import { ClipVideoPlayer } from './ClipVideoPlayer';
import {
  formatConfidencePercent,
  formatEventType,
  formatVideoOffset,
  REVIEW_STATUS_META,
  SEVERITY_META,
} from './surveillanceLabels';

interface VideoEventDetailDrawerProps {
  event: VideoEvent | null;
  onClose: () => void;
  onReview?: (
    eventId: string,
    decision: 'confirmed' | 'false_positive',
    notes?: string
  ) => void;
  onUploadTestClip?: (eventId: string, file: File) => void;
  isReviewing?: boolean;
  isUploading?: boolean;
}

function formatMetaValue(val: unknown): string {
  if (val === null || val === undefined) return '-';
  if (typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean') {
    return String(val);
  }
  return JSON.stringify(val);
}

export const VideoEventDetailDrawer: React.FC<VideoEventDetailDrawerProps> = ({
  event,
  onClose,
  onReview,
  onUploadTestClip,
  isReviewing = false,
  isUploading = false,
}) => {
  const [notes, setNotes] = useState('');

  useEffect(() => {
    setNotes(event?.review_notes ?? '');
  }, [event?.id, event?.review_notes]);

  const reviewMeta = event ? REVIEW_STATUS_META[event.review_status] : null;
  const severityMeta = event
    ? SEVERITY_META[event.severity] || { label: event.severity, badgeClass: 'badge-toc-primary' }
    : null;
  const confidenceLabel = formatConfidencePercent(event?.ai_confidence);
  const offsetLabel = formatVideoOffset(event?.alert_offset_seconds);
  const metadataEntries = event ? Object.entries(event.metadata_json || {}) : [];

  return (
    <Drawer
      isOpen={Boolean(event)}
      onClose={onClose}
      title={event ? formatEventType(event.event_type) : 'Détail alerte vidéo'}
      subtitle={
        event
          ? `${event.magasin_name || 'Magasin'} - ${formatDateTime(event.created_at)}`
          : undefined
      }
      footer={
        event && onReview ? (
          <div className="flex items-center justify-between gap-2 w-full">
            <button
              type="button"
              disabled={isReviewing}
              onClick={() => onReview(event.id, 'false_positive', notes.trim() || undefined)}
              className="btn-secondary flex items-center gap-1.5 text-xs disabled:opacity-50"
            >
              <XCircle className="w-4 h-4 text-emerald-600" />
              <span>Faux positif</span>
            </button>
            <button
              type="button"
              disabled={isReviewing}
              onClick={() => onReview(event.id, 'confirmed', notes.trim() || undefined)}
              className="btn-primary flex items-center gap-1.5 text-xs bg-rose-600 hover:bg-rose-700 disabled:opacity-50"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Confirmer</span>
            </button>
          </div>
        ) : undefined
      }
    >
      {event && (
        <div className="space-y-5">
          <ClipVideoPlayer
            event={event}
            onUploadTestClip={onUploadTestClip}
            isUploading={isUploading}
          />

          <div className="flex flex-wrap items-center gap-2">
            {reviewMeta && <span className={reviewMeta.badgeClass}>{reviewMeta.label}</span>}
            {severityMeta && <span className={severityMeta.badgeClass}>{severityMeta.label}</span>}
            <span className="badge-toc-primary">{formatEventType(event.event_type)}</span>
            {event.uniform_detected !== null && event.uniform_detected !== undefined && (
              <span className={event.uniform_detected ? 'badge-toc-success' : 'badge-toc-warning'}>
                {event.uniform_detected ? 'Uniforme détecté' : 'Sans uniforme'}
              </span>
            )}
            {(event.detected_employee_names || []).map((empName) => (
              <span key={empName} className="badge-toc-primary">
                Employé : {empName}
              </span>
            ))}
          </div>

          <div className="rounded-2xl border border-[#E8EFF5] dark:border-dark-600 bg-white dark:bg-dark-800 p-4 space-y-2.5 text-xs">
            <h4 className="font-bold uppercase tracking-wider text-[11px] text-[#5A7184] dark:text-slate-400">
              Contexte opérationnel
            </h4>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <span className="text-[#5A7184] dark:text-slate-400 block">Magasin</span>
                <span className="font-semibold text-[#1C2B3A] dark:text-white">
                  {event.magasin_name || event.magasin_id}
                </span>
              </div>
              <div>
                <span className="text-[#5A7184] dark:text-slate-400 block">Caméra</span>
                <span className="font-semibold text-[#1C2B3A] dark:text-white">
                  {event.camera_name || 'Non attribuée'}
                </span>
              </div>
              <div>
                <span className="text-[#5A7184] dark:text-slate-400 block">Début</span>
                <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                  {formatDateTime(event.started_at)}
                </span>
              </div>
              <div>
                <span className="text-[#5A7184] dark:text-slate-400 block">Fin</span>
                <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                  {formatDateTime(event.ended_at)}
                </span>
              </div>
              <div>
                <span className="text-[#5A7184] dark:text-slate-400 block">Source</span>
                <span className="font-medium text-[#1C2B3A] dark:text-slate-200">
                  {event.source}
                </span>
              </div>
              {offsetLabel && (
                <div>
                  <span className="text-[#5A7184] dark:text-slate-400 block">Repère vidéo</span>
                  <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                    {offsetLabel}
                  </span>
                </div>
              )}
              {event.vente_sync_id && (
                <div>
                  <span className="text-[#5A7184] dark:text-slate-400 block">Vente liée</span>
                  <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                    {event.vente_sync_id}
                  </span>
                </div>
              )}
              {event.cash_session_id && (
                <div>
                  <span className="text-[#5A7184] dark:text-slate-400 block">Session caisse</span>
                  <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                    {event.cash_session_id}
                  </span>
                </div>
              )}
              {event.decaissement_sync_id && (
                <div>
                  <span className="text-[#5A7184] dark:text-slate-400 block">Décaissement lié</span>
                  <span className="font-mono text-[#1C2B3A] dark:text-slate-200">
                    {event.decaissement_sync_id}
                  </span>
                </div>
              )}
            </div>

            {metadataEntries.length > 0 && (
              <div className="pt-2 border-t border-[#E8EFF5] dark:border-dark-600 grid grid-cols-2 gap-2">
                {metadataEntries.map(([key, val]) => (
                  <div key={key}>
                    <span className="text-[#5A7184] dark:text-slate-400 block">{key}</span>
                    <span className="font-mono text-[#1C2B3A] dark:text-slate-200 break-all">
                      {formatMetaValue(val)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {(event.ai_summary || confidenceLabel || event.ai_category || event.metadata_json?.ai_status === 'processing' || event.metadata_json?.ai_status === 'failed') && (
            <div className="rounded-2xl border border-[#BCE3FA] dark:border-[#29ABE2]/30 bg-[#F0F9FE] dark:bg-[#29ABE2]/10 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 font-bold text-[#1C2B3A] dark:text-white">
                  <Sparkles className="w-4 h-4 text-[#29ABE2]" />
                  <span>Analyse IA</span>
                </div>
                {confidenceLabel && (
                  <span className="badge-toc-primary font-mono">Confiance {confidenceLabel}</span>
                )}
                {!event.ai_summary && event.metadata_json?.ai_status === 'processing' && (
                  <span className="badge-toc-primary animate-pulse">En cours...</span>
                )}
              </div>
              {event.ai_category && (
                <div className="text-[11px] font-semibold text-[#5A7184] dark:text-slate-300">
                  Catégorie : {event.ai_category}
                </div>
              )}
              {event.ai_summary ? (
                <p className="text-[#1C2B3A] dark:text-slate-200 leading-relaxed">
                  {event.ai_summary}
                </p>
              ) : event.metadata_json?.ai_status === 'processing' ? (
                <p className="text-[#5A7184] dark:text-slate-300 leading-relaxed">
                  Analyse IA en cours... Le résumé apparaîtra automatiquement dès la fin du traitement.
                </p>
              ) : event.metadata_json?.ai_status === 'failed' ? (
                <p className="text-[#5A7184] dark:text-slate-400 leading-relaxed">
                  L'analyse IA textuelle n'a pas pu aboutir pour cet événement.
                </p>
              ) : null}
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor="surveillance-review-notes"
              className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200"
            >
              Note de revue (optionnelle)
            </label>
            <textarea
              id="surveillance-review-notes"
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Ajouter une justification ou un suivi..."
              className="input-toc w-full resize-none text-xs"
            />
          </div>

          {(event.reviewed_by_name || event.reviewed_at) && (
            <div className="text-[11px] text-[#5A7184] dark:text-slate-400">
              Dernière décision par {event.reviewed_by_name || 'Gestionnaire'}
              {event.reviewed_at ? ` le ${formatDateTime(event.reviewed_at)}` : ''}.
            </div>
          )}
        </div>
      )}
    </Drawer>
  );
};
