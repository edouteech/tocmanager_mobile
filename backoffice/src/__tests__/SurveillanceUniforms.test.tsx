import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { SurveillancePage } from '../features/surveillance/SurveillancePage';
import { surveillanceApi, surveillanceRecognitionApi } from '../lib/api';
import { useAuthStore } from '../stores/authStore';
import { useTenantStore } from '../stores/tenantStore';
import { UniformReference, UserBrief } from '../types';

const MAGASINS = [
  { id: 'mag-1', boutique_id: 'btq-1', name: 'Akpakpa', code: 'AKP', is_warehouse: false, is_active: true },
];

const OWNER: UserBrief = {
  id: 'u-1',
  username: 'owner',
  full_name: 'Owner Test',
  email: 'owner@tocmanager.com',
  role: 'owner',
  permissions: ['*'],
  has_pin: true,
  is_active: true,
};

const UNIFORM_REF: UniformReference = {
  id: 'uni-1',
  boutique_id: 'btq-1',
  label: 'Polo Bleu Caisse',
  angle: 'front',
  image_url: '/api/v1/surveillance/uniforms/files/btq-1/uni.png',
  model_name: 'pillow-torso-hsv-v1',
  created_at: '2026-12-17T10:00:00Z',
};

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <DensityProvider>
        <ToastProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </ToastProvider>
      </DensityProvider>
    </QueryClientProvider>
  );
}

describe('TOC-064 UniformReferencesSection', () => {
  beforeEach(() => {
    localStorage.clear();
    useAuthStore.setState({ user: OWNER, token: 'tok', isAuthenticated: true, isPinLocked: false });
    const btq = {
      id: 'btq-1',
      slug: 'btq-1',
      name: 'Kossi',
      currency: 'XOF',
      country: 'BJ',
      owner_user_id: 'u-1',
      magasins: MAGASINS,
      assigned_magasin_ids: [],
      is_active: true,
    };
    useTenantStore.setState({
      boutiques: [btq],
      currentBoutique: btq,
      magasins: MAGASINS,
      currentMagasin: MAGASINS[0],
      isConsolidatedView: false,
      showMagasinPrompt: false,
    });
    vi.spyOn(surveillanceApi, 'getEdgeNodes').mockResolvedValue([]);
    vi.spyOn(surveillanceApi, 'getCameras').mockResolvedValue([]);
    vi.spyOn(surveillanceApi, 'getEvents').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      pages: 1,
      limit: 20,
      summary: { total: 0, pending: 0, confirmed: 0, false_positive: 0 },
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('lists uniform references, uploads multi-angle photo, runs test-match and deletes reference', async () => {
    const listSpy = vi
      .spyOn(surveillanceRecognitionApi, 'getUniformReferences')
      .mockResolvedValue([UNIFORM_REF]);
    const uploadSpy = vi
      .spyOn(surveillanceRecognitionApi, 'uploadUniformReference')
      .mockResolvedValue({ ...UNIFORM_REF, id: 'uni-2', angle: 'back' });
    const testSpy = vi
      .spyOn(surveillanceRecognitionApi, 'testUniformMatch')
      .mockResolvedValue({
        detected: true,
        confidence: 0.94,
        matched_reference_id: 'uni-1',
        matched_label: 'Polo Bleu Caisse',
        skipped_no_refs: false,
      });
    const delSpy = vi
      .spyOn(surveillanceRecognitionApi, 'deleteUniformReference')
      .mockResolvedValue(undefined);

    const { container } = renderWithProviders(<SurveillancePage />);

    fireEvent.click(screen.getByRole('button', { name: /Reconnaissance IA/i }));

    expect(await screen.findByText('Polo Bleu Caisse')).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Angle de l'uniforme/i), { target: { value: 'back' } });
    const fileInputs = container.querySelectorAll('input[type="file"]');
    const testInput = fileInputs[0] as HTMLInputElement;
    const uploadInput = fileInputs[1] as HTMLInputElement;

    const fakeFile = new File([new Uint8Array([137, 80, 78, 71])], 'back.png', { type: 'image/png' });
    fireEvent.change(uploadInput, { target: { files: [fakeFile] } });

    await waitFor(() => {
      expect(uploadSpy).toHaveBeenCalledWith(
        expect.objectContaining({ angle: 'back', label: 'Tenue caisse', file: fakeFile })
      );
    });

    fireEvent.change(testInput, { target: { files: [fakeFile] } });
    expect(await screen.findByText(/Uniforme reconnu \(Polo Bleu Caisse\)/i)).toBeInTheDocument();
    expect(screen.getByText('Score 94 %')).toBeInTheDocument();
    expect(testSpy).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /Supprimer Polo Bleu Caisse/i }));
    await waitFor(() => {
      expect(delSpy).toHaveBeenCalledWith('uni-1');
    });
  });
});
