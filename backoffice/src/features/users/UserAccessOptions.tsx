import React from 'react';
import { Magasin } from '../../types';

interface UserAccessOptionsProps {
  role: 'store_admin' | 'manager' | 'cashier';
  isOwnerTarget: boolean;
  magasins: Magasin[];
  assignedMagasins: string[];
  onToggleMagasin: (magasinId: string) => void;
  canViewLive: boolean;
  onChangeCanViewLive: (next: boolean) => void;
}

const INPUT_LABEL =
  'block text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1.5';

export const UserAccessOptions: React.FC<UserAccessOptionsProps> = ({
  role,
  isOwnerTarget,
  magasins,
  assignedMagasins,
  onToggleMagasin,
  canViewLive,
  onChangeCanViewLive,
}) => (
  <div className="space-y-4">
    <div>
      <label className={INPUT_LABEL}>Magasins Assignés (Points de Vente)</label>
      <div className="space-y-2 p-3 bg-[#F0F9FE] dark:bg-dark-700 rounded-xl border border-[#E8EFF5] dark:border-dark-600">
        {magasins.map((m) => (
          <label key={m.id} className="flex items-center gap-2 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={assignedMagasins.includes(m.id)}
              onChange={() => onToggleMagasin(m.id)}
              className="rounded text-[#29ABE2]"
            />
            <span className="font-medium text-[#1C2B3A] dark:text-slate-200">{m.name}</span>
            {m.is_warehouse && <span className="text-[10px] text-[#5A7184]">(Dépôt)</span>}
          </label>
        ))}
        {magasins.length === 0 && (
          <span className="text-xs text-[#5A7184]">Aucun magasin configuré.</span>
        )}
      </div>
      <span className="text-[11px] text-[#5A7184] mt-1 block">
        Si aucun magasin n&apos;est coché, l&apos;utilisateur aura accès à tous les magasins.
      </span>
    </div>

    {!isOwnerTarget && role === 'manager' && (
      <div className="p-3 rounded-xl border border-[#BCE3FA] dark:border-[#29ABE2]/30 bg-[#F0F9FE] dark:bg-[#29ABE2]/10">
        <label className="flex items-start gap-2.5 text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={canViewLive}
            onChange={(e) => onChangeCanViewLive(e.target.checked)}
            className="mt-0.5 rounded text-[#29ABE2]"
          />
          <span>
            <span className="font-bold text-[#1C2B3A] dark:text-white block">
              Accès au Direct vidéo (surveillance.live)
            </span>
            <span className="text-[11px] text-[#5A7184] dark:text-slate-300">
              Autorise ce gérant à consulter les flux caméras en direct sur le web et mobile.
            </span>
          </span>
        </label>
      </div>
    )}
  </div>
);
