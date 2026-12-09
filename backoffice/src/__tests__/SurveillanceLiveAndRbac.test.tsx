import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { LiveStreamPlayer } from '../features/surveillance/LiveStreamPlayer';
import { SurveillancePage } from '../features/surveillance/SurveillancePage';
import { UserFormModal } from '../features/users/UserFormModal';
import { surveillanceApi } from '../lib/api';
import { useAuthStore } from '../stores/authStore';
import { useTenantStore } from '../stores/tenantStore';
import { Camera, UserBrief } from '../types';

const MAGASINS = [
  { id: 'mag-1', boutique_id: 'btq-1', name: 'Akpakpa', code: 'AKP', is_warehouse: false, is_active: true },
];

const MANAGER_NO_LIVE: UserBrief = {
  id: 'u-m1',
  username: 'mgr1',
  full_name: 'Manager Sans Live',
  email: 'm1@tocmanager.com',
  role: 'manager',
  permissions: ['surveillance.alerts', 'surveillance.cameras'],
  has_pin: false,
  is_active: true,
};

const MANAGER_WITH_LIVE: UserBrief = {
  ...MANAGER_NO_LIVE,
  id: 'u-m2',
  username: 'mgr2',
  permissions: ['surveillance.alerts', 'surveillance.cameras', 'surveillance.live'],
};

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

describe('SurveillanceLiveAndRbac (TOC-056)', () => {
  beforeEach(() => {
    localStorage.clear();
    const btq = {
      id: 'btq-1',
      slug: 'btq-1',
      name: 'Kossi',
      currency: 'XOF',
      country: 'BJ',
      owner_user_id: 'u-owner',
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
    vi.spyOn(surveillanceApi, 'getCameras').mockResolvedValue(CAMERAS);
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

  it('hides Direct tab when manager lacks surveillance.live and shows it when granted', async () => {
    useAuthStore.setState({ user: MANAGER_NO_LIVE, token: 'tok', isAuthenticated: true, isPinLocked: false });
    const { unmount } = renderWithProviders(<SurveillancePage />);
    expect(screen.queryByRole('button', { name: /^Direct$/i })).toBeNull();
    unmount();

    useAuthStore.setState({ user: MANAGER_WITH_LIVE, token: 'tok', isAuthenticated: true, isPinLocked: false });
    const liveSpy = vi.spyOn(surveillanceApi, 'requestLiveToken').mockResolvedValue({
      token: 'live-tok',
      stream_key: 'akp_caisse_1',
      webrtc_url: null,
      hls_url: 'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-tok',
      expires_in: 300,
      live_configured: true,
    });

    const { container } = renderWithProviders(<SurveillancePage />);
    const directTab = screen.getByRole('button', { name: /^Direct$/i });
    fireEvent.click(directTab);

    await waitFor(() => {
      expect(liveSpy).toHaveBeenCalledWith('cam-1');
      const videoEl = container.querySelector('video');
      expect(videoEl?.getAttribute('src')).toBe(
        'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-tok'
      );
    });
  });

  it('shows unconfigured message when live relay is disabled and toggles fullscreen when configured', async () => {
    const liveSpy = vi
      .spyOn(surveillanceApi, 'requestLiveToken')
      .mockResolvedValueOnce({
        token: 'live-tok-off',
        stream_key: 'akp_caisse_1',
        webrtc_url: null,
        hls_url: null,
        expires_in: 300,
        live_configured: false,
      })
      .mockResolvedValueOnce({
        token: 'live-tok-on',
        stream_key: 'akp_caisse_1',
        webrtc_url: null,
        hls_url: 'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-tok-on',
        expires_in: 300,
        live_configured: true,
      });

    const first = renderWithProviders(<LiveStreamPlayer camera={CAMERAS[0]} />);
    expect(
      await screen.findByText(/Relais Direct MediaMTX non configuré sur le serveur/i)
    ).toBeInTheDocument();
    first.unmount();

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const second = render(
      <QueryClientProvider client={qc}>
        <DensityProvider>
          <ToastProvider>
            <MemoryRouter>
              <LiveStreamPlayer camera={{ ...CAMERAS[0], id: 'cam-2' }} />
            </MemoryRouter>
          </ToastProvider>
        </DensityProvider>
      </QueryClientProvider>
    );

    await waitFor(() => expect(liveSpy).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole('button', { name: /Plein écran/i }));
    await waitFor(() => {
      expect(second.container.querySelector('[data-fullscreen="true"]')).not.toBeNull();
    });
  });

  it('shows surveillance.live checkbox only for manager role in UserFormModal', () => {
    const onSubmit = vi.fn();
    renderWithProviders(
      <UserFormModal
        isOpen={true}
        onClose={vi.fn()}
        editingUser={null}
        magasins={MAGASINS}
        isSubmitting={false}
        externalError={null}
        onSubmit={onSubmit}
      />
    );

    expect(screen.queryByText(/Accès au Direct vidéo/i)).toBeNull();

    fireEvent.change(screen.getByPlaceholderText(/caissier_nord/i), {
      target: { value: 'gerant_test' },
    });
    fireEvent.change(screen.getByPlaceholderText('••••••••'), {
      target: { value: 'secret123' },
    });

    const roleSelect = screen.getByRole('combobox');
    fireEvent.change(roleSelect, { target: { value: 'manager' } });

    const liveCheckbox = screen.getByLabelText(/Accès au Direct vidéo/i);
    fireEvent.click(liveCheckbox);
    fireEvent.click(screen.getByRole('button', { name: /Créer le compte/i }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        role: 'manager',
        can_view_surveillance_live: true,
      })
    );
  });
});
