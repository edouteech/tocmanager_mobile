import React, { useState } from 'react';
import { Plus, Video } from 'lucide-react';
import { Camera, EdgeNodeCreated } from '../../types';
import { useAuthStore } from '../../stores/authStore';
import { useTenantStore } from '../../stores/tenantStore';
import { ConfirmModal } from '../../components/common/ConfirmModal';
import { CameraFormModal, CameraFormPayload } from './CameraFormModal';
import { CamerasTable } from './CamerasTable';
import { EdgeNodesSection } from './EdgeNodesSection';
import { useSurveillanceCameras } from './useSurveillanceCameras';

export const SurveillancePage: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const { magasins, currentMagasin, isConsolidatedView } = useTenantStore();
  const [issuedTokenNode, setIssuedTokenNode] = useState<EdgeNodeCreated | null>(null);
  const [isCamModalOpen, setIsCamModalOpen] = useState(false);
  const [editingCamera, setEditingCamera] = useState<Camera | null>(null);
  const [confirmDeleteCam, setConfirmDeleteCam] = useState<Camera | null>(null);

  const canManageNodes =
    user?.role === 'owner' || user?.role === 'store_admin' || user?.role === 'admin' || user?.role === 'merchant';
  const defaultMagasinId = !isConsolidatedView && currentMagasin ? currentMagasin.id : magasins[0]?.id;

  const {
    edgeNodes,
    cameras,
    isLoadingNodes,
    isLoadingCameras,
    createEdgeMutation,
    rotateTokenMutation,
    deleteEdgeMutation,
    createCameraMutation,
    updateCameraMutation,
    deleteCameraMutation,
  } = useSurveillanceCameras((node) => setIssuedTokenNode(node));

  const handleSaveCamera = async (payload: CameraFormPayload) => {
    if (editingCamera) {
      await updateCameraMutation.mutateAsync({
        id: editingCamera.id,
        data: {
          edge_node_id: payload.edge_node_id,
          name: payload.name,
          location: payload.location,
          stream_key: payload.stream_key || undefined,
          is_active: payload.is_active,
        },
      });
    } else {
      await createCameraMutation.mutateAsync(payload);
    }
    setIsCamModalOpen(false);
    setEditingCamera(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#E8F5FD] dark:bg-[#29ABE2]/15 text-[#29ABE2] flex items-center justify-center">
            <Video className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-extrabold text-[#1C2B3A] dark:text-white tracking-tight">
              Vidéosurveillance
            </h1>
            <p className="text-xs text-[#5A7184] dark:text-slate-400">
              Gestion des boîtiers locaux et des caméras par magasin
            </p>
          </div>
        </div>
      </div>

      <EdgeNodesSection
        nodes={edgeNodes}
        isLoading={isLoadingNodes}
        canManageNodes={canManageNodes}
        magasins={magasins}
        defaultMagasinId={defaultMagasinId}
        tokenNode={issuedTokenNode}
        onCloseTokenModal={() => setIssuedTokenNode(null)}
        onCreateNode={(data) => createEdgeMutation.mutateAsync(data)}
        onRotateToken={(id) => rotateTokenMutation.mutate(id)}
        onDeleteNode={(id) => deleteEdgeMutation.mutate(id)}
        isSubmitting={createEdgeMutation.isPending}
      />

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <h2 className="text-sm font-bold text-[#1C2B3A] dark:text-white">
            Caméras ({cameras.length})
          </h2>
          <button
            type="button"
            onClick={() => {
              setEditingCamera(null);
              setIsCamModalOpen(true);
            }}
            className="btn-primary text-xs py-2"
          >
            <Plus className="w-4 h-4" /> Ajouter une caméra
          </button>
        </div>

        <CamerasTable
          cameras={cameras}
          isLoading={isLoadingCameras}
          onEdit={(cam) => {
            setEditingCamera(cam);
            setIsCamModalOpen(true);
          }}
          onDelete={(cam) => setConfirmDeleteCam(cam)}
        />
      </section>

      <CameraFormModal
        isOpen={isCamModalOpen}
        onClose={() => {
          setIsCamModalOpen(false);
          setEditingCamera(null);
        }}
        editingCamera={editingCamera}
        magasins={magasins}
        edgeNodes={edgeNodes}
        defaultMagasinId={defaultMagasinId}
        isSubmitting={createCameraMutation.isPending || updateCameraMutation.isPending}
        onSubmit={handleSaveCamera}
      />

      <ConfirmModal
        isOpen={Boolean(confirmDeleteCam)}
        onClose={() => setConfirmDeleteCam(null)}
        onConfirm={() => {
          if (confirmDeleteCam) deleteCameraMutation.mutate(confirmDeleteCam.id);
          setConfirmDeleteCam(null);
        }}
        title="Supprimer la caméra"
        message={`Confirmer la suppression de « ${confirmDeleteCam?.name || ''} » ?`}
        confirmLabel="Supprimer"
        isPending={deleteCameraMutation.isPending}
      />
    </div>
  );
};
