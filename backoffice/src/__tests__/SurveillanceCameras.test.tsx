import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProtectedRoute } from '../components/layout/ProtectedRoute';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { SurveillancePage } from '../features/surveillance/SurveillancePage';
import { authApi, surveillanceApi } from '../lib/api';
import { useAuthStore } from '../stores/authStore';
import { useTenantStore } from '../stores/tenantStore';
import { Camera, EdgeNode, UserBrief } from '../types';

const MAGASINS = [
  { id: 'mag-1', boutique_id: 'btq-1', name: 'Akpakpa', code: 'AKP', is_warehouse: false, is_active: true },
  { id: 'mag-2', boutique_id: 'btq-1', name: 'Ganhi', code: 'GAN', is_warehouse: false, is_active: true },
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

const NODES: EdgeNode[] = [
  {
    id: 'edge-1',
    boutique_id: 'btq-1',
    magasin_id: 'mag-1',
    magasin_name: 'Akpakpa',
    name: 'Boîtier Akpakpa',
    status: 'online',
    is_active: true,
    created_at: '2026-12-08T10:00:00Z',
    updated_at: '2026-12-08T10:00:00Z',
  },
];

const CAMERAS: Camera[] = [
  {
    id: 'cam-1',
    boutique_id: 'btq-1',
    magasin_id: 'mag-1',
    magasin_name: 'Akpakpa',
    edge_node_id: 'edge-1',
    name: 'Caisse 1',
    location: 'caisse',
    stream_key: 'akp_caisse_1',
    zones_config: {},
    is_active: true,
    status: 'online',
    created_at: '2026-12-08T10:00:00Z',
    updated_at: '2026-12-08T10:00:00Z',
  },
];

function renderSurveillance() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <DensityProvider>
        <ToastProvider>
          <MemoryRouter>
            <SurveillancePage />
          </MemoryRouter>
        </ToastProvider>
      </DensityProvider>
    </QueryClientProvider>
  );
}

describe('SurveillancePage (TOC-049)', () => {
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
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('loads cameras and edge nodes, reloads on magasin change, and rotates edge token', async () => {
    vi.spyOn(surveillanceApi, 'getEvents').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      pages: 1,
      limit: 20,
      summary: { total: 0, pending: 0, confirmed: 0, false_positive: 0 },
    });
    const getNodesSpy = vi.spyOn(surveillanceApi, 'getEdgeNodes').mockResolvedValue(NODES);
    const getCamsSpy = vi.spyOn(surveillanceApi, 'getCameras').mockResolvedValue(CAMERAS);
    const rotateSpy = vi.spyOn(surveillanceApi, 'rotateEdgeToken').mockResolvedValue({
      ...NODES[0],
      plain_api_token: 'tm_edge_btq-1_rotated123',
    });

    renderSurveillance();

    fireEvent.click(screen.getByRole('button', { name: /Caméras & Boîtiers/i }));

    expect(await screen.findByText('Boîtier Akpakpa')).toBeInTheDocument();
    expect(screen.getByText('Caisse 1')).toBeInTheDocument();
    expect(getNodesSpy).toHaveBeenCalledWith('mag-1');
    expect(getCamsSpy).toHaveBeenCalledWith('mag-1');

    fireEvent.click(screen.getByRole('button', { name: /Régénérer token/i }));
    await waitFor(() => {
      expect(rotateSpy).toHaveBeenCalledWith('edge-1');
      expect(screen.getByText('tm_edge_btq-1_rotated123')).toBeInTheDocument();
    });

    act(() => {
      useTenantStore.setState({ currentMagasin: MAGASINS[1] });
    });
    await waitFor(() => {
      expect(getCamsSpy).toHaveBeenCalledWith('mag-2');
    });
  });

  it('creates and deletes a camera via modal and confirm dialog', async () => {
    vi.spyOn(surveillanceApi, 'getEvents').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      pages: 1,
      limit: 20,
      summary: { total: 0, pending: 0, confirmed: 0, false_positive: 0 },
    });
    vi.spyOn(surveillanceApi, 'getEdgeNodes').mockResolvedValue(NODES);
    vi.spyOn(surveillanceApi, 'getCameras').mockResolvedValue(CAMERAS);
    const createCamSpy = vi.spyOn(surveillanceApi, 'createCamera').mockResolvedValue({
      ...CAMERAS[0],
      id: 'cam-2',
      name: 'Entrée Nord',
      stream_key: 'akp_entree_nord',
    });
    const deleteCamSpy = vi.spyOn(surveillanceApi, 'deleteCamera').mockResolvedValue(undefined);

    renderSurveillance();
    fireEvent.click(screen.getByRole('button', { name: /Caméras & Boîtiers/i }));
    expect(await screen.findByText('Caisse 1')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Ajouter une caméra/i }));
    fireEvent.change(screen.getByPlaceholderText(/Ex : Caméra Caisse 1/i), {
      target: { value: 'Entrée Nord' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));

    await waitFor(() => {
      expect(createCamSpy).toHaveBeenCalledWith(
        expect.objectContaining({ name: 'Entrée Nord', location: 'caisse', is_active: true })
      );
    });

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Caisse 1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    await waitFor(() => {
      expect(deleteCamSpy).toHaveBeenCalledWith('cam-1');
    });
  });

  it('blocks cashier role on /surveillance via ProtectedRoute', async () => {
    const cashier: UserBrief = { ...OWNER, id: 'u-2', role: 'cashier' };
    localStorage.setItem('toc_access_token', 'tok-cashier');
    useAuthStore.setState({ user: cashier, token: 'tok-cashier', isAuthenticated: true });
    vi.spyOn(authApi, 'me').mockResolvedValue(cashier);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/surveillance']}>
          <Routes>
            <Route path="/" element={<div>Home</div>} />
            <Route
              path="/surveillance"
              element={
                <ProtectedRoute allowedRoles={['owner', 'store_admin', 'manager', 'merchant']}>
                  <div>Surveillance Allowed</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Home')).toBeInTheDocument();
    });
  });
});
