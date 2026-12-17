import { api } from './client';
import type {
  EmployeeFaceReference,
  FaceRecognitionConfig,
  UniformAngle,
  UniformMatchResult,
  UniformReference,
} from '../../types';

export const surveillanceRecognitionApi = {
  getUniformReferences: () =>
    api.get<UniformReference[]>('/surveillance/uniforms').then((r) => r.data),

  uploadUniformReference: (params: { file: File; label: string; angle: UniformAngle }) => {
    const formData = new FormData();
    formData.append('label', params.label);
    formData.append('angle', params.angle);
    formData.append('file', params.file);
    return api.post<UniformReference>('/surveillance/uniforms', formData).then((r) => r.data);
  },

  deleteUniformReference: (refId: string) =>
    api.delete(`/surveillance/uniforms/${refId}`).then(() => undefined),

  testUniformMatch: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api
      .post<UniformMatchResult>('/surveillance/uniforms/test-match', formData)
      .then((r) => r.data);
  },

  getFaceConfig: () =>
    api.get<FaceRecognitionConfig>('/surveillance/faces/config').then((r) => r.data),

  updateFaceConfig: (enabled: boolean) =>
    api.patch<FaceRecognitionConfig>('/surveillance/faces/config', { enabled }).then((r) => r.data),

  getEmployeeFaces: (userId?: string) =>
    api
      .get<EmployeeFaceReference[]>('/surveillance/faces', {
        params: userId ? { user_id: userId } : undefined,
      })
      .then((r) => r.data),

  enrollEmployeeFace: (params: { userId: string; file: File; consentConfirmed: boolean }) => {
    const formData = new FormData();
    formData.append('consent_confirmed', params.consentConfirmed ? 'true' : 'false');
    formData.append('file', params.file);
    return api
      .post<EmployeeFaceReference>(`/surveillance/faces/employees/${params.userId}`, formData)
      .then((r) => r.data);
  },

  deleteEmployeeFace: (refId: string) =>
    api.delete(`/surveillance/faces/${refId}`).then(() => undefined),
};
