import React from 'react';
import { Edit2, Trash2, Video } from 'lucide-react';
import { Camera } from '../../types';
import { useDensity } from '../../context/DensityContext';

interface CamerasTableProps {
  cameras: Camera[];
  isLoading: boolean;
  onEdit: (cam: Camera) => void;
  onDelete: (cam: Camera) => void;
}

const LOCATION_LABELS: Record<string, string> = {
  caisse: 'Caisse',
  entree: 'Entrée',
  reserve: 'Réserve',
  rayon: 'Rayon',
};

export const CamerasTable: React.FC<CamerasTableProps> = ({
  cameras,
  isLoading,
  onEdit,
  onDelete,
}) => {
  const { tableClasses } = useDensity();

  return (
    <div className="card-toc overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-[#E8EFF5] dark:border-dark-600 bg-[#F0F9FE] dark:bg-dark-700/60">
              <th className={tableClasses.th}>Caméra</th>
              <th className={tableClasses.th}>Magasin</th>
              <th className={tableClasses.th}>Zone</th>
              <th className={tableClasses.th}>Stream Key</th>
              <th className={tableClasses.th}>Statut</th>
              <th className={tableClasses.th}>Corrélation POS</th>
              <th className={`${tableClasses.th} text-right`}>Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E8EFF5] dark:divide-dark-600">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-6 py-10 text-center text-xs text-[#5A7184]">
                  Chargement des caméras...
                </td>
              </tr>
            ) : cameras.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-10 text-center text-xs text-[#5A7184]">
                  Aucune caméra déclarée sur ce magasin.
                </td>
              </tr>
            ) : (
              cameras.map((cam) => (
                <tr key={cam.id} className="hover:bg-[#F0F9FE]/40 dark:hover:bg-dark-700/40 transition">
                  <td className={tableClasses.td}>
                    <div className="flex items-center gap-2 font-bold text-[#1C2B3A] dark:text-white">
                      <Video className="w-4 h-4 text-[#29ABE2] shrink-0" />
                      <span>{cam.name}</span>
                    </div>
                  </td>
                  <td className={`${tableClasses.td} text-xs text-[#5A7184] dark:text-slate-300`}>
                    {cam.magasin_name || 'Magasin'}
                  </td>
                  <td className={tableClasses.td}>
                    <span className="badge-toc-primary">{LOCATION_LABELS[cam.location] || cam.location}</span>
                  </td>
                  <td className={`${tableClasses.td} font-mono text-xs text-[#5A7184] dark:text-slate-300`}>
                    {cam.stream_key}
                  </td>
                  <td className={tableClasses.td}>
                    <span className={cam.status === 'online' ? 'badge-toc-success' : 'badge-toc-warning'}>
                      {cam.status === 'online' ? 'Connectée' : 'Hors ligne'}
                    </span>
                  </td>
                  <td className={tableClasses.td}>
                    <span className={cam.is_active ? 'badge-toc-success' : 'badge-toc-danger'}>
                      {cam.is_active ? 'Active' : 'En pause'}
                    </span>
                  </td>
                  <td className={`${tableClasses.td} text-right`}>
                    <div className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => onEdit(cam)}
                        className="p-1.5 text-[#5A7184] hover:text-[#29ABE2] hover:bg-[#E8F5FD] dark:hover:bg-dark-700 rounded-xl transition"
                        aria-label={`Modifier ${cam.name}`}
                      >
                        <Edit2 className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDelete(cam)}
                        className="p-1.5 text-[#5A7184] hover:text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/30 rounded-xl transition"
                        aria-label={`Supprimer ${cam.name}`}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
