import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { Camera, CameraLocation, EdgeNode, Magasin } from '../../types';
import { Modal } from '../../components/common/Modal';

export interface CameraFormPayload {
  magasin_id?: string;
  edge_node_id?: string | null;
  name: string;
  location: CameraLocation;
  stream_key?: string | null;
  is_active: boolean;
}

interface CameraFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  editingCamera: Camera | null;
  magasins: Magasin[];
  edgeNodes: EdgeNode[];
  defaultMagasinId?: string;
  isSubmitting: boolean;
  onSubmit: (payload: CameraFormPayload) => Promise<void>;
}

export const CameraFormModal: React.FC<CameraFormModalProps> = ({
  isOpen,
  onClose,
  editingCamera,
  magasins,
  edgeNodes,
  defaultMagasinId,
  isSubmitting,
  onSubmit,
}) => {
  const [name, setName] = useState('');
  const [magasinId, setMagasinId] = useState('');
  const [edgeNodeId, setEdgeNodeId] = useState('');
  const [location, setLocation] = useState<CameraLocation>('caisse');
  const [streamKey, setStreamKey] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    if (editingCamera) {
      setName(editingCamera.name);
      setMagasinId(editingCamera.magasin_id);
      setEdgeNodeId(editingCamera.edge_node_id || '');
      setLocation(editingCamera.location);
      setStreamKey(editingCamera.stream_key);
      setIsActive(editingCamera.is_active);
      setShowAdvanced(true);
    } else {
      setName('');
      setMagasinId(defaultMagasinId || magasins[0]?.id || '');
      setEdgeNodeId('');
      setLocation('caisse');
      setStreamKey('');
      setIsActive(true);
      setShowAdvanced(false);
    }
  }, [isOpen, editingCamera, defaultMagasinId, magasins]);

  const scopedNodes = edgeNodes.filter((n) => !magasinId || n.magasin_id === magasinId);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await onSubmit({
      magasin_id: editingCamera ? undefined : magasinId || undefined,
      edge_node_id: edgeNodeId || null,
      name: name.trim(),
      location,
      stream_key: streamKey.trim() || undefined,
      is_active: isActive,
    });
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={editingCamera ? 'Modifier la caméra' : 'Ajouter une caméra'}
      subtitle="Le stream_key est généré automatiquement si laissé vide."
      footer={
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="btn-secondary text-xs">
            Annuler
          </button>
          <button type="submit" form="camera-form" disabled={isSubmitting} className="btn-primary text-xs">
            {isSubmitting ? 'Enregistrement...' : 'Enregistrer'}
          </button>
        </div>
      }
    >
      <form id="camera-form" onSubmit={handleSubmit} className="space-y-3.5">
        {!editingCamera && (
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Magasin</label>
            <select
              value={magasinId}
              onChange={(e) => {
                setMagasinId(e.target.value);
                setEdgeNodeId('');
              }}
              className="input-toc"
              required
            >
              {magasins.map((m) => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
          </div>
        )}

        <div>
          <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Nom de la caméra</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Ex : Caméra Caisse 1"
            className="input-toc"
            required
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Zone / Emplacement</label>
            <select
              value={location}
              onChange={(e) => setLocation(e.target.value as CameraLocation)}
              className="input-toc"
            >
              <option value="caisse">Caisse</option>
              <option value="entree">Entrée</option>
              <option value="reserve">Réserve</option>
              <option value="rayon">Rayon</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Boîtier EdgeNode</label>
            <select
              value={edgeNodeId}
              onChange={(e) => setEdgeNodeId(e.target.value)}
              className="input-toc"
            >
              <option value="">Aucun boîtier (mode test POS)</option>
              {scopedNodes.map((n) => (
                <option key={n.id} value={n.id}>{n.name}</option>
              ))}
            </select>
          </div>
        </div>

        <label className="flex items-center gap-2 text-xs font-semibold text-[#1C2B3A] dark:text-slate-200 cursor-pointer">
          <input
            type="checkbox"
            checked={isActive}
            onChange={(e) => setIsActive(e.target.checked)}
            className="rounded border-[#E8EFF5] text-[#29ABE2]"
          />
          <span>Caméra active pour la corrélation POS</span>
        </label>

        <div className="pt-1 border-t border-[#E8EFF5] dark:border-dark-600">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="flex items-center gap-1.5 text-xs font-semibold text-[#5A7184] hover:text-[#29ABE2]"
          >
            {showAdvanced ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>Options avancées (stream_key)</span>
          </button>
          {showAdvanced && (
            <div className="mt-2">
              <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">
                Stream Key personnalisé (optionnel)
              </label>
              <input
                type="text"
                value={streamKey}
                onChange={(e) => setStreamKey(e.target.value)}
                placeholder="Auto-généré si vide (ex : a1_caisse_1)"
                className="input-toc font-mono text-xs"
              />
            </div>
          )}
        </div>
      </form>
    </Modal>
  );
};
