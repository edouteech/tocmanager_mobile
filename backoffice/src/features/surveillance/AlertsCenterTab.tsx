import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, ShieldAlert, Video, XCircle } from 'lucide-react';
import { PaginationControls } from '../../components/common/PaginationControls';
import { SummaryChipItem, SummaryChipsRow } from '../../components/common/SummaryChipsRow';
import { useDensity } from '../../context/DensityContext';
import { formatDateTime } from '../../lib/formatters';
import { Camera, VideoEvent } from '../../types';
import {
  EVENT_TYPE_LABELS,
  formatClipStatusShort,
  formatConfidencePercent,
  formatEventType,
  REVIEW_STATUS_META,
  SEVERITY_META,
} from './surveillanceLabels';
import { useSurveillanceAlerts } from './useSurveillanceAlerts';
import { VideoEventDetailDrawer } from './VideoEventDetailDrawer';

interface AlertsCenterTabProps {
  cameras: Camera[];
}

const REVIEW_FILTERS = [
  { value: '', label: 'Toutes' },
  { value: 'pending', label: 'En attente' },
  { value: 'confirmed', label: 'Confirmées' },
  { value: 'false_positive', label: 'Faux positifs' },
];

export const AlertsCenterTab: React.FC<AlertsCenterTabProps> = ({ cameras }) => {
  const { tableClasses } = useDensity();
  const [selectedEvent, setSelectedEvent] = useState<VideoEvent | null>(null);

  const {
    events,
    total,
    pages,
    summary,
    isLoading,
    isFetching,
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
  } = useSurveillanceAlerts({
    onEventUpdated: (updated) => setSelectedEvent(updated),
  });

  const chips: SummaryChipItem[] = [
    { label: 'Total alertes', value: summary.total, color: 'primary', icon: <ShieldAlert className="w-4 h-4" /> },
    { label: 'En attente', value: summary.pending, color: 'warning', icon: <Clock className="w-4 h-4" /> },
    { label: 'Confirmées', value: summary.confirmed, color: 'danger', icon: <AlertTriangle className="w-4 h-4" /> },
    { label: 'Faux positifs', value: summary.false_positive, color: 'success', icon: <CheckCircle2 className="w-4 h-4" /> },
  ];

  return (
    <div className="space-y-4">
      <SummaryChipsRow chips={chips} />

      <div className="card-toc p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {REVIEW_FILTERS.map((opt) => {
            const active = reviewStatus === opt.value;
            return (
              <button
                key={opt.value || 'all'}
                type="button"
                onClick={() => setReviewStatus(opt.value)}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition ${
                  active
                    ? 'bg-[#29ABE2] text-white'
                    : 'bg-[#F0F9FE] dark:bg-dark-700 text-[#5A7184] dark:text-slate-300 hover:bg-[#E8F5FD]'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filtrer par type d'événement"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="input-toc text-xs bg-white dark:bg-dark-700"
          >
            <option value="">Tous les types</option>
            {Object.entries(EVENT_TYPE_LABELS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filtrer par caméra"
            value={cameraId}
            onChange={(e) => setCameraId(e.target.value)}
            className="input-toc text-xs bg-white dark:bg-dark-700"
          >
            <option value="">Toutes les caméras</option>
            {cameras.map((cam) => (
              <option key={cam.id} value={cam.id}>
                {cam.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="card-toc overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#E8EFF5] dark:border-dark-600 bg-[#F0F9FE] dark:bg-dark-700/60">
                <th className={tableClasses.th}>Date</th>
                <th className={tableClasses.th}>Événement</th>
                <th className={tableClasses.th}>Caméra</th>
                <th className={tableClasses.th}>Sévérité</th>
                <th className={tableClasses.th}>IA / Clip</th>
                <th className={tableClasses.th}>Statut</th>
                <th className={`${tableClasses.th} text-right`}>Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E8EFF5] dark:divide-dark-600">
              {isLoading ? (
                <tr>
                  <td colSpan={7} className="px-6 py-10 text-center text-xs text-[#5A7184]">
                    Chargement des alertes vidéo...
                  </td>
                </tr>
              ) : events.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-10 text-center text-xs text-[#5A7184]">
                    Aucune alerte vidéo pour les filtres sélectionnés.
                  </td>
                </tr>
              ) : (
                events.map((ev) => {
                  const statusMeta = REVIEW_STATUS_META[ev.review_status];
                  const sevMeta = SEVERITY_META[ev.severity] || {
                    label: ev.severity,
                    badgeClass: 'badge-toc-primary',
                  };
                  const conf = formatConfidencePercent(ev.ai_confidence);

                  return (
                    <tr
                      key={ev.id}
                      onClick={() => setSelectedEvent(ev)}
                      className="cursor-pointer hover:bg-[#F0F9FE]/40 dark:hover:bg-dark-700/40 transition"
                    >
                      <td className={`${tableClasses.td} text-xs font-mono whitespace-nowrap text-[#5A7184] dark:text-slate-300`}>
                        {formatDateTime(ev.created_at)}
                      </td>
                      <td className={tableClasses.td}>
                        <div className="font-bold text-xs text-[#1C2B3A] dark:text-white">
                          {formatEventType(ev.event_type)}
                        </div>
                        <div className="text-[11px] text-[#5A7184] dark:text-slate-400">
                          {ev.magasin_name || 'Magasin'}
                        </div>
                      </td>
                      <td className={`${tableClasses.td} text-xs text-[#5A7184] dark:text-slate-300`}>
                        {ev.camera_name || 'Caméra non assignée'}
                      </td>
                      <td className={tableClasses.td}>
                        <span className={sevMeta.badgeClass}>{sevMeta.label}</span>
                      </td>
                      <td className={tableClasses.td}>
                        <div className="text-xs text-[#1C2B3A] dark:text-slate-200 max-w-[220px] truncate">
                          {ev.ai_summary
                            || (ev.metadata_json?.ai_status === 'processing'
                              ? 'Analyse IA en cours...'
                              : formatClipStatusShort(ev.clip_status))}
                        </div>
                        {conf && (
                          <div className="text-[10px] font-mono text-[#5A7184] dark:text-slate-400">
                            Score IA : {conf}
                          </div>
                        )}
                      </td>
                      <td className={tableClasses.td}>
                        <span className={statusMeta.badgeClass}>{statusMeta.label}</span>
                      </td>
                      <td className={`${tableClasses.td} text-right`} onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => setSelectedEvent(ev)}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold text-[#29ABE2] hover:bg-[#E8F5FD] dark:hover:bg-dark-700 transition"
                        >
                          {ev.clip_status === 'expired' || ev.clip_status === 'failed' ? (
                            <XCircle className="w-3.5 h-3.5 text-slate-400" />
                          ) : (
                            <Video className="w-3.5 h-3.5" />
                          )}
                          <span>Voir le clip</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <PaginationControls
        page={page}
        pages={pages}
        total={total}
        limit={limit}
        onPageChange={setPage}
        onLimitChange={(nextLimit) => {
          setLimit(nextLimit);
          setPage(1);
        }}
        itemLabel="alertes"
        isFetching={isFetching}
      />

      <VideoEventDetailDrawer
        event={selectedEvent}
        onClose={() => setSelectedEvent(null)}
        onReview={(eventId, decision, reviewNotes) =>
          reviewMutation.mutate({ eventId, decision, reviewNotes })
        }
        onUploadTestClip={(eventId, file) => uploadClipMutation.mutate({ eventId, file })}
        isReviewing={reviewMutation.isPending}
        isUploading={uploadClipMutation.isPending}
      />
    </div>
  );
};
