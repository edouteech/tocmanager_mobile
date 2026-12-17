import { api } from './client';
import type {
  Camera,
  CameraLocation,
  ClipPlaybackToken,
  EdgeNode,
  EdgeNodeCreated,
  LiveStreamToken,
  PaginatedResponse,
  SurveillanceSummary,
  VideoEvent,
  VideoEventLookupMap,
  VideoEventReviewStatus,
  VideoRecording,
} from '../../types';

export const surveillanceApi = {
  getEdgeNodes: (magasinId?: string) =>
    api
      .get<EdgeNode[]>('/surveillance/edge-nodes', {
        params: magasinId ? { magasin_id: magasinId } : undefined,
      })
      .then((r) => r.data),

  createEdgeNode: (data: { magasin_id?: string; name: string; firmware_version?: string }) =>
    api.post<EdgeNodeCreated>('/surveillance/edge-nodes', data).then((r) => r.data),

  rotateEdgeToken: (nodeId: string) =>
    api.post<EdgeNodeCreated>(`/surveillance/edge-nodes/${nodeId}/rotate-token`).then((r) => r.data),

  deleteEdgeNode: (nodeId: string) =>
    api.delete(`/surveillance/edge-nodes/${nodeId}`).then(() => undefined),

  getCameras: (magasinId?: string) =>
    api
      .get<Camera[]>('/surveillance/cameras', {
        params: magasinId ? { magasin_id: magasinId } : undefined,
      })
      .then((r) => r.data),

  createCamera: (data: {
    magasin_id?: string;
    edge_node_id?: string | null;
    name: string;
    location: CameraLocation;
    stream_key?: string | null;
    is_active?: boolean;
  }) => api.post<Camera>('/surveillance/cameras', data).then((r) => r.data),

  updateCamera: (
    cameraId: string,
    data: {
      edge_node_id?: string | null;
      name?: string;
      location?: CameraLocation;
      stream_key?: string;
      is_active?: boolean;
    }
  ) => api.patch<Camera>(`/surveillance/cameras/${cameraId}`, data).then((r) => r.data),

  deleteCamera: (cameraId: string) =>
    api.delete(`/surveillance/cameras/${cameraId}`).then(() => undefined),

  getEvents: (params?: {
    magasin_id?: string;
    camera_id?: string;
    review_status?: string;
    event_type?: string;
    page?: number;
    limit?: number;
  }) =>
    api
      .get<PaginatedResponse<VideoEvent, SurveillanceSummary>>('/surveillance/events', { params })
      .then((r) => r.data),

  lookupEvents: (data: {
    vente_sync_ids?: string[];
    cash_session_ids?: string[];
    decaissement_sync_ids?: string[];
  }) => api.post<VideoEventLookupMap>('/surveillance/events/lookup', data).then((r) => r.data),

  requestClipToken: (eventId: string) =>
    api.post<ClipPlaybackToken>(`/surveillance/events/${eventId}/clip-token`).then((r) => r.data),

  uploadTestClip: (eventId: string, file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post<VideoEvent>(`/surveillance/events/${eventId}/clip/upload`, formData).then((r) => r.data);
  },

  reviewEvent: (
    eventId: string,
    data: { review_status: Exclude<VideoEventReviewStatus, 'pending'>; review_notes?: string }
  ) => api.post<VideoEvent>(`/surveillance/events/${eventId}/review`, data).then((r) => r.data),

  requestLiveToken: (cameraId: string) =>
    api
      .post<LiveStreamToken>(`/surveillance/cameras/${cameraId}/live-token`)
      .then((r) => r.data),

  getRecordings: (params?: { magasin_id?: string; camera_id?: string; limit?: number }) =>
    api.get<VideoRecording[]>('/surveillance/recordings', { params }).then((r) => r.data),
};
