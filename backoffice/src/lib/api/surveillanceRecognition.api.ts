import { api } from './client';
import type { UniformAngle, UniformMatchResult, UniformReference } from '../../types';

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
};
