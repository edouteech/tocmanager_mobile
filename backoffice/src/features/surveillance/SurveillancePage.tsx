import React, { useState } from 'react';
import { Bell, Cctv, Plus, Radio, ScanFace, Video } from 'lucide-react';
import { Camera, EdgeNodeCreated } from '../../types';
import { useAuthStore } from '../../stores/authStore';
import { useTenantStore } from '../../stores/tenantStore';
import { ConfirmModal } from '../../components/common/ConfirmModal';
import { AlertsCenterTab } from './AlertsCenterTab';
import { CameraFormModal, CameraFormPayload } from './CameraFormModal';
import { CamerasTable } from './CamerasTable';
import { EdgeNodesSection } from './EdgeNodesSection';
import { EmployeeFacesSection } from './EmployeeFacesSection';
import { LiveCamerasTab } from './LiveCamerasTab';
import { UniformReferencesSection } from './UniformReferencesSection';
import { useSurveillanceCameras } from './useSurveillanceCameras';

type SurveillanceTab = 'alerts' | 'cameras' | 'live' | 'recognition';

export const SurveillancePage: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const { magasins, currentMagasin, isConsolidatedView } = useTenantStore();
  const [activeTab, setActiveTab] = useState<SurveillanceTab>('alerts');
  const [issuedTokenNode, setIssuedTokenNode] = useState<EdgeNodeCreated | null>(null);
  const [isCamModalOpen, setIsCamModalOpen] = useState(false);
  const [editingCamera, setEditingCamera] = useState<Camera | null>(null);
  const [confirmDeleteCam, setConfirmDeleteCam] = useState<Camera | null>(null);

  const canManageNodes =
    user?.role === 'owner' || user?.role === 'store_admin' || user?.role === 'admin' || user?.role === 'merchant';
  const canViewLive = Boolean(
    user &&
      (canManageNodes ||
        (user.permissions || []).includes('*') ||
        (user.permissions || []).includes('surveillance.live'))
  );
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
              Centre d&apos;alertes vidéo, relecture des clips et gestion des boîtiers locaux
            </p>
          </div>
        </div>

        <div className="inline-flex rounded-xl bg-[#F0F9FE] dark:bg-dark-800 p-1 border border-[#E8EFF5] dark:border-dark-600 self-start">
          <button
            type="button"
            onClick={() => setActiveTab('alerts')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              activeTab === 'alerts'
                ? 'bg-[#29ABE2] text-white shadow-sm'
                : 'text-[#5A7184] dark:text-slate-300 hover:text-[#1C2B3A]'
            }`}
          >
            <Bell className="w-3.5 h-3.5" />
            <span>Centre d&apos;alertes</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('cameras')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              activeTab === 'cameras'
                ? 'bg-[#29ABE2] text-white shadow-sm'
                : 'text-[#5A7184] dark:text-slate-300 hover:text-[#1C2B3A]'
            }`}
          >
            <Cctv className="w-3.5 h-3.5" />
            <span>Caméras & Boîtiers</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('recognition')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              activeTab === 'recognition'
                ? 'bg-[#29ABE2] text-white shadow-sm'
                : 'text-[#5A7184] dark:text-slate-300 hover:text-[#1C2B3A]'
            }`}
          >
            <ScanFace className="w-3.5 h-3.5" />
            <span>Reconnaissance IA</span>
          </button>
          {canViewLive && (
            <button
              type="button"
              onClick={() => setActiveTab('live')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                activeTab === 'live'
                  ? 'bg-[#29ABE2] text-white shadow-sm'
                  : 'text-[#5A7184] dark:text-slate-300 hover:text-[#1C2B3A]'
              }`}
            >
              <Radio className="w-3.5 h-3.5" />
              <span>Direct</span>
            </button>
          )}
        </div>
      </div>

      {activeTab === 'live' && canViewLive ? (
        <LiveCamerasTab cameras={cameras} />
      ) : activeTab === 'recognition' ? (
        <div className="space-y-6">
          <UniformReferencesSection canManage={canManageNodes} />
          <EmployeeFacesSection canManage={canManageNodes} />
        </div>
      ) : activeTab === 'alerts' || (activeTab === 'live' && !canViewLive) ? (
        <AlertsCenterTab cameras={cameras} />
      ) : (
        <>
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
        </>
      )}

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
