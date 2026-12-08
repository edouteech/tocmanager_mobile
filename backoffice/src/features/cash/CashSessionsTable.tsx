import React from 'react';
import { History, Video } from 'lucide-react';
import { formatDateTime, formatMoney } from '../../lib/formatters';
import { CashRegisterSession, VideoEvent } from '../../types';

interface CashSessionsTableProps {
  history: CashRegisterSession[];
  isLoading: boolean;
  linkedVideoEvents?: Record<string, VideoEvent>;
  onOpenVideo?: (event: VideoEvent) => void;
}

export const CashSessionsTable: React.FC<CashSessionsTableProps> = ({
  history,
  isLoading,
  linkedVideoEvents = {},
  onOpenVideo,
}) => {
  const hasAnyVideo =
    Boolean(onOpenVideo) && history.some((s) => Boolean(linkedVideoEvents[s.id]));

  return (
    <div className="card-toc overflow-x-auto">
      <div className="px-5 py-3.5 border-b border-slate-100 dark:border-dark-600 flex items-center gap-2 text-xs font-extrabold uppercase text-slate-500">
        <History className="w-4 h-4 text-brand-500" />
        <span>Historique des Clôtures Z</span>
      </div>
      {isLoading ? (
        <div className="p-10 text-center text-xs text-slate-400">Chargement...</div>
      ) : history.length === 0 ? (
        <div className="p-10 text-center text-xs text-slate-400">Aucune session enregistrée.</div>
      ) : (
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 dark:bg-dark-700/60 border-b border-slate-200 dark:border-dark-600 text-[11px] uppercase text-slate-500">
            <tr>
              <th className="py-3 px-4">Magasin</th>
              <th className="py-3 px-4">Ouverture</th>
              <th className="py-3 px-4">Statut</th>
              <th className="py-3 px-4 text-right">Fond Initial</th>
              <th className="py-3 px-4 text-right">Attendu Esp.</th>
              <th className="py-3 px-4 text-right">Déclaré Esp.</th>
              <th className="py-3 px-4 text-right">Écart</th>
              {hasAnyVideo && <th className="py-3 px-4 text-right">Vidéo</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-dark-600">
            {history.map((s) => {
              const linkedEvent = linkedVideoEvents[s.id];
              return (
                <tr key={s.id}>
                  <td className="py-2.5 px-4 font-bold">{s.magasin_name || s.magasin_id}</td>
                  <td className="py-2.5 px-4 text-slate-500">{formatDateTime(s.opened_at)}</td>
                  <td className="py-2.5 px-4">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        s.status === 'open'
                          ? 'bg-emerald-100 text-emerald-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {s.status === 'open' ? 'OUVERTE' : 'CLÔTURÉE'}
                    </span>
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono">
                    {formatMoney(s.opening_balance)}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono">
                    {s.expected_cash != null ? formatMoney(s.expected_cash) : '-'}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono">
                    {s.declared_cash != null ? formatMoney(s.declared_cash) : '-'}
                  </td>
                  <td
                    className={`py-2.5 px-4 text-right font-mono font-bold ${
                      (s.discrepancy || 0) < 0 ? 'text-rose-600' : 'text-emerald-600'
                    }`}
                  >
                    {s.discrepancy != null ? formatMoney(s.discrepancy) : '-'}
                  </td>
                  {hasAnyVideo && (
                    <td className="py-2.5 px-4 text-right">
                      {linkedEvent && onOpenVideo ? (
                        <button
                          type="button"
                          onClick={() => onOpenVideo(linkedEvent)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl text-xs font-bold text-[#29ABE2] hover:bg-[#E8F5FD] dark:hover:bg-dark-700 transition"
                          aria-label="Voir la vidéo"
                        >
                          <Video className="w-3.5 h-3.5" />
                          <span>Voir la vidéo</span>
                        </button>
                      ) : (
                        <span className="text-slate-300 dark:text-slate-600">-</span>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
};
