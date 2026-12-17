import React, { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ScanFace, ShieldCheck, Trash2, Upload } from 'lucide-react';
import { surveillanceRecognitionApi, usersApi } from '../../lib/api';
import { useToast } from '../../context/ToastContext';
import { EmployeeFaceReference, FaceRecognitionConfig, UserBrief } from '../../types';
import { formatDateTime } from '../../lib/formatters';
import { extractApiError } from './surveillanceLabels';

interface EmployeeFacesSectionProps {
  canManage: boolean;
}

export const EmployeeFacesSection: React.FC<EmployeeFacesSectionProps> = ({ canManage }) => {
  const qc = useQueryClient();
  const toast = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [selectedUserId, setSelectedUserId] = useState('');
  const [consentConfirmed, setConsentConfirmed] = useState(false);

  const configQuery = useQuery<FaceRecognitionConfig>({
    queryKey: ['surveillance-face-config'],
    queryFn: () => surveillanceRecognitionApi.getFaceConfig(),
  });

  const facesQuery = useQuery<EmployeeFaceReference[]>({
    queryKey: ['surveillance-faces'],
    queryFn: () => surveillanceRecognitionApi.getEmployeeFaces(),
  });

  const usersQuery = useQuery<UserBrief[]>({
    queryKey: ['users-for-faces'],
    queryFn: () => usersApi.getAll(),
    enabled: canManage,
  });

  const toggleMutation = useMutation({
    mutationFn: (enabled: boolean) => surveillanceRecognitionApi.updateFaceConfig(enabled),
    onSuccess: (cfg) => {
      qc.invalidateQueries({ queryKey: ['surveillance-face-config'] });
      toast.success(cfg.enabled ? 'Reconnaissance faciale activée.' : 'Reconnaissance faciale désactivée.');
    },
    onError: (err) => toast.error(extractApiError(err, 'Impossible de modifier la configuration.')),
  });

  const enrollMutation = useMutation({
    mutationFn: (file: File) =>
      surveillanceRecognitionApi.enrollEmployeeFace({
        userId: selectedUserId,
        file,
        consentConfirmed,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveillance-faces'] });
      toast.success('Empreinte faciale enregistrée localement (aucune photo brute conservée).');
    },
    onError: (err) => toast.error(extractApiError(err, "Échec de l'enregistrement facial.")),
  });

  const deleteMutation = useMutation({
    mutationFn: (refId: string) => surveillanceRecognitionApi.deleteEmployeeFace(refId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveillance-faces'] });
      toast.success('Empreinte faciale supprimée.');
    },
    onError: (err) => toast.error(extractApiError(err, 'Suppression impossible.')),
  });

  const isEnabled = Boolean(configQuery.data?.enabled);
  const employees = (usersQuery.data || []).filter((u) => u.is_active !== false);
  const refs = facesQuery.data || [];

  return (
    <section className="card-toc p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#E8F5FD] dark:bg-[#29ABE2]/15 text-[#29ABE2] flex items-center justify-center">
            <ScanFace className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-[#1C2B3A] dark:text-white">
              Reconnaissance faciale locale (Employés)
            </h2>
            <p className="text-xs text-[#5A7184] dark:text-slate-400">
              Désactivée par défaut : identifie le personnel sur CPU pour éviter de fausses alertes de zone.
            </p>
          </div>
        </div>

        {canManage && (
          <label className="inline-flex items-center gap-2 text-xs font-bold text-[#1C2B3A] dark:text-white cursor-pointer">
            <input
              type="checkbox"
              aria-label="Activer la reconnaissance faciale"
              checked={isEnabled}
              disabled={toggleMutation.isPending || configQuery.isLoading}
              onChange={(e) => toggleMutation.mutate(e.target.checked)}
              className="rounded border-slate-300 text-[#29ABE2] focus:ring-[#29ABE2]"
            />
            <span>{isEnabled ? 'Activée' : 'Désactivée (RGPD)'}</span>
          </label>
        )}
      </div>

      <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-amber-800 dark:text-amber-200 text-xs flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          Données biométriques : obtenez le consentement explicite de l&apos;employé selon votre législation locale. Seul le vecteur mathématique est conservé en base.
        </span>
      </div>

      {canManage && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end bg-[#F8FBFD] dark:bg-dark-800/70 p-3.5 rounded-xl border border-[#E8EFF5] dark:border-dark-600">
          <div>
            <label className="block text-[11px] font-bold text-[#5A7184] mb-1">Employé</label>
            <select
              aria-label="Sélectionner un employé"
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
              className="input-toc text-xs bg-white dark:bg-dark-700"
            >
              <option value="">Choisir un collaborateur...</option>
              {employees.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name || u.username} ({u.role})
                </option>
              ))}
            </select>
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-[#1C2B3A] dark:text-slate-200 cursor-pointer pb-2">
            <input
              type="checkbox"
              checked={consentConfirmed}
              onChange={(e) => setConsentConfirmed(e.target.checked)}
              className="rounded border-slate-300 text-[#29ABE2] focus:ring-[#29ABE2]"
            />
            <span>Consentement employé confirmé</span>
          </label>

          <div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = '';
                if (f) enrollMutation.mutate(f);
              }}
            />
            <button
              type="button"
              disabled={!selectedUserId || !consentConfirmed || enrollMutation.isPending}
              onClick={() => fileInputRef.current?.click()}
              className="btn-primary text-xs w-full justify-center py-2 disabled:opacity-50"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{enrollMutation.isPending ? 'Extraction...' : 'Uploader photo claire'}</span>
            </button>
          </div>
        </div>
      )}

      {facesQuery.isLoading ? (
        <p className="text-xs text-[#5A7184]">Chargement des empreintes employé...</p>
      ) : refs.length === 0 ? (
        <p className="text-xs text-[#5A7184] py-2">
          Aucune empreinte faciale enregistrée pour cette boutique.
        </p>
      ) : (
        <div className="divide-y divide-[#E8EFF5] dark:divide-dark-600 rounded-xl border border-[#E8EFF5] dark:border-dark-600">
          {refs.map((ref) => (
            <div key={ref.id} className="p-3 flex items-center justify-between gap-3 text-xs">
              <div className="flex items-center gap-2.5 min-w-0">
                <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
                <div className="min-w-0">
                  <div className="font-bold text-[#1C2B3A] dark:text-white truncate">
                    {ref.employee_name || ref.user_id}
                  </div>
                  <div className="text-[11px] text-[#5A7184] dark:text-slate-400">
                    Qualité {Math.round(ref.quality_score * 100)} % · Consentement le {formatDateTime(ref.consent_recorded_at)}
                  </div>
                </div>
              </div>
              {canManage && (
                <button
                  type="button"
                  aria-label={`Révoquer empreinte ${ref.employee_name || ref.user_id}`}
                  onClick={() => deleteMutation.mutate(ref.id)}
                  className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
};
