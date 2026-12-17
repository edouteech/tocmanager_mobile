import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { EmployeeFacesSection } from '../features/surveillance/EmployeeFacesSection';
import { surveillanceRecognitionApi, usersApi } from '../lib/api';
import { EmployeeFaceReference, UserBrief } from '../types';

const EMPLOYEES: UserBrief[] = [
  {
    id: 'emp-1',
    username: 'moussa',
    full_name: 'Moussa K.',
    email: 'moussa@tocmanager.com',
    role: 'cashier',
    permissions: [],
    has_pin: true,
    is_active: true,
  },
];

const FACE_REF: EmployeeFaceReference = {
  id: 'face-1',
  boutique_id: 'btq-1',
  user_id: 'emp-1',
  employee_name: 'Moussa K.',
  model_name: 'pillow-face-local-v1',
  quality_score: 0.92,
  consent_recorded_at: '2026-12-17T10:00:00Z',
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

describe('TOC-065 EmployeeFacesSection', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  beforeEach(() => {
    vi.spyOn(usersApi, 'getAll').mockResolvedValue(EMPLOYEES);
    vi.spyOn(surveillanceRecognitionApi, 'getFaceConfig').mockResolvedValue({
      enabled: false,
      provider: 'pillow_local',
      threshold: 0.8,
    });
    vi.spyOn(surveillanceRecognitionApi, 'getEmployeeFaces').mockResolvedValue([FACE_REF]);
  });

  it('toggles RGPD opt-in, requires consent, enrolls employee photo and revokes reference', async () => {
    const updateCfgSpy = vi
      .spyOn(surveillanceRecognitionApi, 'updateFaceConfig')
      .mockResolvedValue({ enabled: true, provider: 'pillow_local', threshold: 0.8 });
    const enrollSpy = vi
      .spyOn(surveillanceRecognitionApi, 'enrollEmployeeFace')
      .mockResolvedValue(FACE_REF);
    const deleteSpy = vi
      .spyOn(surveillanceRecognitionApi, 'deleteEmployeeFace')
      .mockResolvedValue(undefined);

    const { container } = renderWithProviders(<EmployeeFacesSection canManage={true} />);

    expect(await screen.findByText('Moussa K.')).toBeInTheDocument();

    const toggleCheckbox = screen.getByLabelText(/Activer la reconnaissance faciale/i);
    fireEvent.click(toggleCheckbox);
    await waitFor(() => expect(updateCfgSpy).toHaveBeenCalledWith(true));

    const uploadBtn = screen.getByRole('button', { name: /Uploader photo claire/i });
    expect(uploadBtn).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/Sélectionner un employé/i), {
      target: { value: 'emp-1' },
    });
    fireEvent.click(screen.getByLabelText(/Consentement employé confirmé/i));
    expect(uploadBtn).not.toBeDisabled();

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const fakeFile = new File([new Uint8Array([137, 80, 78, 71])], 'moussa.png', { type: 'image/png' });
    fireEvent.change(fileInput, { target: { files: [fakeFile] } });

    await waitFor(() => {
      expect(enrollSpy).toHaveBeenCalledWith({
        userId: 'emp-1',
        file: fakeFile,
        consentConfirmed: true,
      });
    });

    fireEvent.click(screen.getByRole('button', { name: /Révoquer empreinte Moussa K\./i }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith('face-1'));
  });
});
