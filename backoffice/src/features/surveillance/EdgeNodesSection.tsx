import React, { useState } from 'react';
import { Copy, Cpu, KeyRound, Plus, Trash2 } from 'lucide-react';
import { EdgeNode, EdgeNodeCreated, Magasin } from '../../types';
import { Modal } from '../../components/common/Modal';
import { ConfirmModal } from '../../components/common/ConfirmModal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime } from '../../lib/formatters';

interface EdgeNodesSectionProps {
  nodes: EdgeNode[];
  isLoading: boolean;
  canManageNodes: boolean;
  magasins: Magasin[];
  defaultMagasinId?: string;
  tokenNode: EdgeNodeCreated | null;
  onCloseTokenModal: () => void;
  onCreateNode: (data: { magasin_id?: string; name: string; firmware_version?: string }) => Promise<unknown>;
  onRotateToken: (nodeId: string) => void;
  onDeleteNode: (nodeId: string) => void;
  isSubmitting: boolean;
}

export const EdgeNodesSection: React.FC<EdgeNodesSectionProps> = ({
  nodes,
  isLoading,
  canManageNodes,
  magasins,
  defaultMagasinId,
  tokenNode,
  onCloseTokenModal,
  onCreateNode,
  onRotateToken,
  onDeleteNode,
  isSubmitting,
}) => {
  const { success } = useToast();
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [name, setName] = useState('');
  const [magasinId, setMagasinId] = useState(defaultMagasinId || magasins[0]?.id || '');
  const [firmware, setFirmware] = useState('');
  const [confirmDelete, setConfirmDelete] = useState<EdgeNode | null>(null);

  const openCreate = () => {
    setName('');
    setFirmware('');
    setMagasinId(defaultMagasinId || magasins[0]?.id || '');
    setIsAddOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await onCreateNode({
      magasin_id: magasinId || undefined,
      name: name.trim(),
      firmware_version: firmware.trim() || undefined,
    });
    setIsAddOpen(false);
  };

  const copyToken = () => {
    if (!tokenNode?.plain_api_token) return;
    navigator.clipboard?.writeText(tokenNode.plain_api_token).catch(() => undefined);
    success('Token copié dans le presse-papiers.');
  };

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h2 className="text-sm font-bold text-[#1C2B3A] dark:text-white">Boîtiers boutique (EdgeNode)</h2>
          <p className="text-xs text-[#5A7184] dark:text-slate-400">
            Passerelles locales connectées en HTTPS sortant pour le transfert sécurisé des clips.
          </p>
        </div>
        {canManageNodes && (
          <button type="button" onClick={openCreate} className="btn-secondary text-xs py-2">
            <Plus className="w-4 h-4" /> Ajouter un boîtier
          </button>
        )}
      </div>

      {isLoading ? (
        <div className="card-toc p-6 text-center text-xs text-[#5A7184]">Chargement des boîtiers...</div>
      ) : nodes.length === 0 ? (
        <div className="card-toc p-6 text-center text-xs text-[#5A7184]">
          Aucun boîtier déclaré. Vous pouvez ajouter des caméras directement pour les tests POS.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {nodes.map((node) => (
            <div key={node.id} className="card-toc p-4 flex flex-col gap-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <Cpu className="w-4 h-4 text-[#29ABE2] shrink-0" />
                  <span className="font-bold text-sm text-[#1C2B3A] dark:text-white truncate">{node.name}</span>
                </div>
                <span className={node.status === 'online' ? 'badge-toc-success' : 'badge-toc-danger'}>
                  {node.status === 'online' ? 'En ligne' : 'Hors ligne'}
                </span>
              </div>
              <div className="text-xs text-[#5A7184] dark:text-slate-400">
                {node.magasin_name || 'Magasin'} {node.firmware_version ? `• ${node.firmware_version}` : ''}
              </div>
              <div className="text-[11px] text-[#9FB3C8]">
                Heartbeat : {node.last_heartbeat_at ? formatDateTime(node.last_heartbeat_at) : 'Jamais connecté'}
              </div>
              {canManageNodes && (
                <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#E8EFF5] dark:border-dark-600">
                  <button
                    type="button"
                    onClick={() => onRotateToken(node.id)}
                    className="btn-secondary text-[11px] py-1.5 px-2.5"
                  >
                    <KeyRound className="w-3.5 h-3.5" /> Régénérer token
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(node)}
                    className="p-1.5 text-[#5A7184] hover:text-rose-500 rounded-lg transition"
                    aria-label={`Supprimer ${node.name}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <Modal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Ajouter un boîtier EdgeNode"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setIsAddOpen(false)} className="btn-secondary text-xs">
              Annuler
            </button>
            <button type="submit" form="edge-node-form" disabled={isSubmitting} className="btn-primary text-xs">
              {isSubmitting ? 'Enregistrement...' : 'Créer le boîtier'}
            </button>
          </div>
        }
      >
        <form id="edge-node-form" onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Magasin</label>
            <select
              value={magasinId}
              onChange={(e) => setMagasinId(e.target.value)}
              className="input-toc"
              required
            >
              {magasins.map((m) => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">Nom du boîtier</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ex : Mini-PC Akpakpa N100"
              className="input-toc"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-bold text-[#1C2B3A] dark:text-slate-200 mb-1">
              Version firmware (optionnelle)
            </label>
            <input
              type="text"
              value={firmware}
              onChange={(e) => setFirmware(e.target.value)}
              placeholder="v1.0.0"
              className="input-toc"
            />
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(tokenNode)}
        onClose={onCloseTokenModal}
        title={`Token Edge — ${tokenNode?.name || ''}`}
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" onClick={copyToken} className="btn-primary text-xs">
              <Copy className="w-3.5 h-3.5" /> Copier le token
            </button>
          </div>
        }
      >
        <p className="text-xs text-[#5A7184] dark:text-slate-300">
          Ce token est affiché une seule fois. Copiez-le dans la configuration du boîtier local.
        </p>
        <div className="p-3 rounded-xl bg-[#F0F9FE] dark:bg-dark-700 border border-[#BAE3F9] dark:border-dark-600 font-mono text-xs break-all text-[#134B64] dark:text-brand-300">
          {tokenNode?.plain_api_token}
        </div>
      </Modal>

      <ConfirmModal
        isOpen={Boolean(confirmDelete)}
        onClose={() => setConfirmDelete(null)}
        onConfirm={() => {
          if (confirmDelete) onDeleteNode(confirmDelete.id);
          setConfirmDelete(null);
        }}
        title="Supprimer le boîtier"
        message={`Confirmer la suppression de « ${confirmDelete?.name || ''} » ? Les caméras associées resteront configurées.`}
        confirmLabel="Supprimer"
      />
    </section>
  );
};
