export type CameraLocation = 'caisse' | 'entree' | 'reserve' | 'rayon';
export type VideoEventReviewStatus = 'pending' | 'confirmed' | 'false_positive';
export type ClipStatus = 'local_only' | 'requested' | 'uploading' | 'ready' | 'expired' | 'failed';

export interface EdgeNode {
  id: string;
  boutique_id: string;
  magasin_id: string;
  magasin_name?: string | null;
  name: string;
  status: 'online' | 'offline' | string;
  last_heartbeat_at?: string | null;
  firmware_version?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface EdgeNodeCreated extends EdgeNode {
  plain_api_token: string;
}

export interface Camera {
  id: string;
  boutique_id: string;
  magasin_id: string;
  magasin_name?: string | null;
  edge_node_id?: string | null;
  name: string;
  location: CameraLocation;
  stream_key: string;
  zones_config: Record<string, unknown>;
  is_active: boolean;
  status: 'online' | 'offline' | string;
  created_at: string;
  updated_at: string;
}

export interface VideoEvent {
  id: string;
  boutique_id: string;
  magasin_id: string;
  magasin_name?: string | null;
  camera_id?: string | null;
  camera_name?: string | null;
  source: 'edge' | 'pos_correlation' | string;
  event_type: string;
  severity: 'low' | 'medium' | 'high' | string;
  started_at: string;
  ended_at: string;
  vente_sync_id?: string | null;
  cash_session_id?: string | null;
  decaissement_sync_id?: string | null;
  metadata_json: Record<string, unknown>;
  clip_status: ClipStatus;
  recording_id?: string | null;
  alert_timestamp?: string | null;
  alert_offset_seconds?: number | null;
  uniform_detected?: boolean | null;
  uniform_confidence?: number | null;
  detected_employee_ids?: string[] | null;
  detected_employee_names?: string[] | null;
  ai_summary?: string | null;
  ai_confidence?: number | null;
  ai_category?: string | null;
  review_status: VideoEventReviewStatus;
  review_notes?: string | null;
  reviewed_by_user_id?: string | null;
  reviewed_by_name?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}

export interface SurveillanceSummary {
  total: number;
  pending: number;
  confirmed: number;
  false_positive: number;
}

export interface VideoEventLookupMap {
  ventes: Record<string, VideoEvent>;
  cash_sessions: Record<string, VideoEvent>;
  decaissements: Record<string, VideoEvent>;
}

export interface ClipPlaybackToken {
  token: string;
  playback_url: string;
  expires_in: number;
  seek_offset_seconds?: number | null;
  recording_id?: string | null;
  playback_mode?: 'clip' | 'recording' | string;
}

export type UniformAngle = 'front' | 'back' | 'side_left' | 'side_right' | 'other';

export interface UniformReference {
  id: string;
  boutique_id: string;
  label: string;
  angle: UniformAngle | string;
  image_url: string;
  model_name: string;
  created_at: string;
}

export interface UniformMatchResult {
  detected?: boolean | null;
  confidence?: number | null;
  matched_reference_id?: string | null;
  matched_label?: string | null;
  skipped_no_refs: boolean;
  model_name?: string | null;
}

export interface FaceRecognitionConfig {
  enabled: boolean;
  provider: string;
  threshold: number;
}

export interface EmployeeFaceReference {
  id: string;
  boutique_id: string;
  user_id: string;
  employee_name?: string | null;
  model_name: string;
  quality_score: number;
  consent_recorded_at: string;
  created_at: string;
}

export interface VideoRecording {
  id: string;
  boutique_id: string;
  magasin_id: string;
  camera_id: string;
  camera_name?: string | null;
  stream_key?: string | null;
  started_at: string;
  ended_at?: string | null;
  duration_seconds?: number | null;
  file_size_bytes: number;
  status: 'recording' | 'ready' | 'expired' | 'failed' | string;
  created_at: string;
  updated_at: string;
}

export interface LiveStreamToken {
  token: string;
  stream_key: string;
  webrtc_url?: string | null;
  hls_url?: string | null;
  expires_in: number;
  live_configured: boolean;
}
