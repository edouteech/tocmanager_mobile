import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { surveillanceApi } from '../../lib/api';
import { useTenantContextKey, useTenantStore } from '../../stores/tenantStore';
import { useToast } from '../../context/ToastContext';
import { Camera, EdgeNode, EdgeNodeCreated } from '../../types';

export function useSurveillanceCameras(onTokenIssued: (node: EdgeNodeCreated) => void) {
  const queryClient = useQueryClient();
  const { currentMagasin, isConsolidatedView } = useTenantStore();
  const [boutiqueKey, magasinKey] = useTenantContextKey();
  const { success, error: toastError } = useToast();

  const activeMagasinId = !isConsolidatedView && currentMagasin ? currentMagasin.id : undefined;

  const edgeNodesQuery = useQuery<EdgeNode[]>({
    queryKey: ['surveillance-edge-nodes', boutiqueKey, magasinKey],
    queryFn: () => surveillanceApi.getEdgeNodes(activeMagasinId),
  });

  const camerasQuery = useQuery<Camera[]>({
    queryKey: ['surveillance-cameras', boutiqueKey, magasinKey],
    queryFn: () => surveillanceApi.getCameras(activeMagasinId),
  });

  const extractErr = (err: unknown, fallback: string) => {
    const e = err as { response?: { data?: { detail?: string } } };
    return e?.response?.data?.detail || fallback;
  };

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ['surveillance-edge-nodes'] });
    queryClient.invalidateQueries({ queryKey: ['surveillance-cameras'] });
  };

  const createEdgeMutation = useMutation({
    mutationFn: (data: Parameters<typeof surveillanceApi.createEdgeNode>[0]) =>
      surveillanceApi.createEdgeNode(data),
    onSuccess: (created) => {
      invalidateAll();
      success('Boîtier EdgeNode ajouté.');
      onTokenIssued(created);
    },
    onError: (err) => toastError(extractErr(err, 'Erreur lors de la création du boîtier.')),
  });

  const rotateTokenMutation = useMutation({
    mutationFn: (nodeId: string) => surveillanceApi.rotateEdgeToken(nodeId),
    onSuccess: (rotated) => {
      invalidateAll();
      success('Nouveau token Edge généré.');
      onTokenIssued(rotated);
    },
    onError: (err) => toastError(extractErr(err, 'Erreur lors de la régénération du token.')),
  });

  const deleteEdgeMutation = useMutation({
    mutationFn: (nodeId: string) => surveillanceApi.deleteEdgeNode(nodeId),
    onSuccess: () => {
      invalidateAll();
      success('Boîtier supprimé.');
    },
    onError: (err) => toastError(extractErr(err, 'Impossible de supprimer le boîtier.')),
  });

  const createCameraMutation = useMutation({
    mutationFn: (data: Parameters<typeof surveillanceApi.createCamera>[0]) =>
      surveillanceApi.createCamera(data),
    onSuccess: () => {
      invalidateAll();
      success('Caméra enregistrée.');
    },
    onError: (err) => toastError(extractErr(err, 'Erreur lors de la création de la caméra.')),
  });

  const updateCameraMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Parameters<typeof surveillanceApi.updateCamera>[1] }) =>
      surveillanceApi.updateCamera(id, data),
    onSuccess: () => {
      invalidateAll();
      success('Caméra mise à jour.');
    },
    onError: (err) => toastError(extractErr(err, 'Erreur lors de la modification de la caméra.')),
  });

  const deleteCameraMutation = useMutation({
    mutationFn: (cameraId: string) => surveillanceApi.deleteCamera(cameraId),
    onSuccess: () => {
      invalidateAll();
      success('Caméra supprimée.');
    },
    onError: (err) => toastError(extractErr(err, 'Impossible de supprimer la caméra.')),
  });

  return {
    edgeNodes: edgeNodesQuery.data ?? [],
    cameras: camerasQuery.data ?? [],
    isLoadingNodes: edgeNodesQuery.isLoading,
    isLoadingCameras: camerasQuery.isLoading,
    createEdgeMutation,
    rotateTokenMutation,
    deleteEdgeMutation,
    createCameraMutation,
    updateCameraMutation,
    deleteCameraMutation,
  };
}
