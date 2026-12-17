import React, { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, ScanSearch, Shirt, Trash2, Upload, XCircle } from 'lucide-react';
import { surveillanceRecognitionApi } from '../../lib/api';
import { UniformAngle, UniformMatchResult, UniformReference } from '../../types';
import { extractApiError, resolvePlaybackUrl } from './surveillanceLabels';
import { useToast } from '../../context/ToastContext';

interface UniformReferencesSectionProps {
  canManage: boolean;
}

const ANGLE_LABELS: Record<UniformAngle, string> = {
  front: 'Face',
  back: 'Dos',
  side_left: 'Profil gauche',
  side_right: 'Profil droit',
  other: 'Autre angle',
};

export const UniformReferencesSection: React.FC<UniformReferencesSectionProps> = ({ canManage }) => {
  const qc = useQueryClient();
  const toast = useToast();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const testInputRef = useRef<HTMLInputElement>(null);

  const [label, setLabel] = useState('Tenue caisse');
  const [angle, setAngle] = useState<UniformAngle>('front');
  const [testResult, setTestResult] = useState<UniformMatchResult | null>(null);

  const refsQuery = useQuery<UniformReference[]>({
    queryKey: ['surveillance-uniforms'],
    queryFn: () => surveillanceRecognitionApi.getUniformReferences(),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => surveillanceRecognitionApi.uploadUniformReference({ file, label, angle }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveillance-uniforms'] });
      toast.success('Photo uniforme enregistrée.');
    },
    onError: (err) => toast.error(extractApiError(err, "Erreur d'upload de l'uniforme.")),
  });

  const deleteMutation = useMutation({
    mutationFn: (refId: string) => surveillanceRecognitionApi.deleteUniformReference(refId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveillance-uniforms'] });
      toast.success('Référence uniforme supprimée.');
    },
    onError: (err) => toast.error(extractApiError(err, 'Suppression impossible.')),
  });

  const testMutation = useMutation({
    mutationFn: (file: File) => surveillanceRecognitionApi.testUniformMatch(file),
    onSuccess: (res) => setTestResult(res),
    onError: (err) => toast.error(extractApiError(err, 'Test de détection impossible.')),
  });

  const refs = refsQuery.data || [];

  return (
    <section className="card-toc p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#E8F5FD] dark:bg-[#29ABE2]/15 text-[#29ABE2] flex items-center justify-center">
            <Shirt className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-[#1C2B3A] dark:text-white">
              Uniformes du magasin (multi-angles)
            </h2>
            <p className="text-xs text-[#5A7184] dark:text-slate-400">
              Modèle unique partagé sans ré-entraînement : les empreintes visuelles sont isolées par boutique.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <input
            ref={testInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = '';
              if (f) testMutation.mutate(f);
            }}
          />
          <button
            type="button"
            disabled={testMutation.isPending}
            onClick={() => testInputRef.current?.click()}
            className="btn-secondary text-xs py-1.5"
          >
            <ScanSearch className="w-3.5 h-3.5" />
            <span>{testMutation.isPending ? 'Analyse...' : 'Tester une image'}</span>
          </button>
        </div>
      </div>

      {canManage && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end bg-[#F8FBFD] dark:bg-dark-800/70 p-3.5 rounded-xl border border-[#E8EFF5] dark:border-dark-600">
          <div>
            <label className="block text-[11px] font-bold text-[#5A7184] mb-1">Libellé</label>
            <input
              type="text"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Ex: Polo bleu caisse"
              className="input-toc text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-[#5A7184] mb-1">Angle de vue</label>
            <select
              aria-label="Angle de l'uniforme"
              value={angle}
              onChange={(e) => setAngle(e.target.value as UniformAngle)}
              className="input-toc text-xs bg-white dark:bg-dark-700"
            >
              {Object.entries(ANGLE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <div>
            <input
              ref={uploadInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = '';
                if (f) uploadMutation.mutate(f);
              }}
            />
            <button
              type="button"
              disabled={uploadMutation.isPending}
              onClick={() => uploadInputRef.current?.click()}
              className="btn-primary text-xs w-full justify-center py-2"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{uploadMutation.isPending ? 'Envoi...' : 'Uploader photo uniforme'}</span>
            </button>
          </div>
        </div>
      )}

      {testResult && (
        <div className="p-3 rounded-xl border border-[#BCE3FA] dark:border-[#29ABE2]/30 bg-[#F0F9FE] dark:bg-[#29ABE2]/10 text-xs flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold text-[#1C2B3A] dark:text-white">
            {testResult.detected ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            ) : (
              <XCircle className="w-4 h-4 text-amber-500" />
            )}
            <span>
              {testResult.skipped_no_refs
                ? 'Aucune photo de référence enregistrée pour cette boutique.'
                : testResult.detected
                ? `Uniforme reconnu (${testResult.matched_label || 'Uniforme'})`
                : 'Uniforme non reconnu sous le seuil de sécurité.'}
            </span>
          </div>
          {testResult.confidence !== null && testResult.confidence !== undefined && (
            <span className="font-mono badge-toc-primary">
              Score {Math.round(testResult.confidence * 100)} %
            </span>
          )}
        </div>
      )}

      {refsQuery.isLoading ? (
        <p className="text-xs text-[#5A7184]">Chargement des références uniformes...</p>
      ) : refs.length === 0 ? (
        <p className="text-xs text-[#5A7184] py-2">
          Aucun uniforme configuré pour cette boutique. Ajoutez plusieurs angles (face, dos, profils).
        </p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {refs.map((ref) => (
            <div
              key={ref.id}
              className="rounded-xl border border-[#E8EFF5] dark:border-dark-600 bg-white dark:bg-dark-800 overflow-hidden"
            >
              <img
                src={resolvePlaybackUrl(ref.image_url)}
                alt={`${ref.label} (${ref.angle})`}
                className="w-full h-28 object-cover bg-slate-100"
              />
              <div className="p-2.5 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-xs font-bold text-[#1C2B3A] dark:text-white truncate">
                    {ref.label}
                  </div>
                  <div className="text-[11px] text-[#5A7184]">
                    {ANGLE_LABELS[ref.angle as UniformAngle] || ref.angle}
                  </div>
                </div>
                {canManage && (
                  <button
                    type="button"
                    aria-label={`Supprimer ${ref.label}`}
                    onClick={() => deleteMutation.mutate(ref.id)}
                    className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};
