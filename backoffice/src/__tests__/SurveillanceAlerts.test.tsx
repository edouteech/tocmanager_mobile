import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { CashSessionsTable } from '../features/cash/CashSessionsTable';
import { ExpensesTable } from '../features/expenses/ExpensesTable';
import { SalesTable } from '../features/sales/SalesTable';
import { ClipVideoPlayer } from '../features/surveillance/ClipVideoPlayer';
import {
  EVENT_TYPE_LABELS,
  formatClipStatusShort,
  formatEventType,
} from '../features/surveillance/surveillanceLabels';
import { SurveillancePage } from '../features/surveillance/SurveillancePage';
import { surveillanceApi } from '../lib/api';
import { useAuthStore } from '../stores/authStore';
import { useTenantStore } from '../stores/tenantStore';
import {
  Camera,
  CashRegisterSession,
  Decaissement,
  UserBrief,
  Vente,
  VideoEvent,
} from '../types';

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

const EVENT_REQUESTED: VideoEvent = {
  id: 'evt-1',
  boutique_id: 'btq-1',
  magasin_id: 'mag-1',
  magasin_name: 'Akpakpa',
  camera_id: 'cam-1',
  camera_name: 'Caisse 1',
  source: 'pos_correlation',
  event_type: 'sale_refund',
  severity: 'high',
  started_at: '2026-12-08T12:00:00Z',
  ended_at: '2026-12-08T12:01:00Z',
  vente_sync_id: 'vente-sync-1',
  cash_session_id: 'sess-1',
  decaissement_sync_id: null,
  metadata_json: { amount: 25000 },
  clip_status: 'requested',
  ai_summary: 'Remboursement sans client devant la caisse.',
  ai_confidence: 0.91,
  ai_category: 'suspicious_refund',
  review_status: 'pending',
  review_notes: null,
  reviewed_by_user_id: null,
  reviewed_by_name: null,
  reviewed_at: null,
  created_at: '2026-12-08T12:00:30Z',
};

const EVENT_READY: VideoEvent = {
  ...EVENT_REQUESTED,
  id: 'evt-2',
  event_type: 'cash_discrepancy',
  clip_status: 'ready',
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

describe('SurveillanceAlerts (TOC-053)', () => {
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

  it('loads paginated events, reviews as false_positive, disables buttons while pending and updates badge', async () => {
    vi.spyOn(surveillanceApi, 'getEdgeNodes').mockResolvedValue([]);
    vi.spyOn(surveillanceApi, 'getCameras').mockResolvedValue(CAMERAS);
    vi.spyOn(surveillanceApi, 'getEvents').mockResolvedValue({
      items: [EVENT_REQUESTED],
      total: 1,
      page: 1,
      pages: 1,
      limit: 20,
      summary: { total: 1, pending: 1, confirmed: 0, false_positive: 0 },
    });

    let resolveReview!: (value: VideoEvent) => void;
    const reviewSpy = vi.spyOn(surveillanceApi, 'reviewEvent').mockImplementation(
      () =>
        new Promise<VideoEvent>((resolve) => {
          resolveReview = resolve;
        })
    );

    renderWithProviders(<SurveillancePage />);

    const openClipBtn = await screen.findByRole('button', { name: /Voir le clip/i });
    expect(screen.getByText('Remboursement sans client devant la caisse.')).toBeInTheDocument();
    fireEvent.click(openClipBtn);

    const fpBtn = await screen.findByRole('button', { name: 'Faux positif' });
    const confirmBtn = screen.getByRole('button', { name: 'Confirmer' });
    fireEvent.click(fpBtn);

    await waitFor(() => {
      expect(fpBtn).toBeDisabled();
      expect(confirmBtn).toBeDisabled();
      expect(reviewSpy).toHaveBeenCalledWith('evt-1', {
        review_status: 'false_positive',
        review_notes: undefined,
      });
    });

    resolveReview({
      ...EVENT_REQUESTED,
      review_status: 'false_positive',
      reviewed_by_name: 'Owner Test',
    });

    await waitFor(() => {
      expect(screen.getAllByText('Faux positif').length).toBeGreaterThanOrEqual(2);
    });
  });

  it('does not render video or request clip token when clip_status is requested', () => {
    const tokenSpy = vi.spyOn(surveillanceApi, 'requestClipToken');
    const { container } = renderWithProviders(<ClipVideoPlayer event={EVENT_REQUESTED} />);

    expect(screen.getByText(/Clip vidéo indisponible pour le moment/i)).toBeInTheDocument();
    expect(container.querySelector('video')).toBeNull();
    expect(tokenSpy).not.toHaveBeenCalled();
  });

  it('displays clip failure status without requesting clip token when clip_status is failed', () => {
    const tokenSpy = vi.spyOn(surveillanceApi, 'requestClipToken');
    const eventFailed: VideoEvent = {
      ...EVENT_REQUESTED,
      id: 'evt-failed',
      clip_status: 'failed',
    };
    const { container } = renderWithProviders(<ClipVideoPlayer event={eventFailed} />);

    expect(
      screen.getByText('Échec de récupération du clip vidéo par le boîtier local.')
    ).toBeInTheDocument();
    expect(formatClipStatusShort('failed')).toBe('Clip indisponible');
    expect(container.querySelector('video')).toBeNull();
    expect(tokenSpy).not.toHaveBeenCalled();
  });

  it('requests playback token, renders HTML5 video and toggles fullscreen when clip_status is ready', async () => {
    const tokenSpy = vi.spyOn(surveillanceApi, 'requestClipToken').mockResolvedValue({
      token: 'tok-clip-1',
      playback_url: '/api/v1/surveillance/clips/stream?token=tok-clip-1',
      expires_in: 300,
    });

    const { container } = renderWithProviders(<ClipVideoPlayer event={EVENT_READY} />);

    await waitFor(() => {
      const videoEl = container.querySelector('video');
      expect(videoEl).not.toBeNull();
      expect(videoEl?.getAttribute('src')).toBe(
        '/api/v1/surveillance/clips/stream?token=tok-clip-1'
      );
    });
    expect(tokenSpy).toHaveBeenCalledWith('evt-2');

    const fsButton = screen.getByRole('button', { name: /Plein écran/i });
    fireEvent.click(fsButton);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Quitter plein écran/i })).toBeInTheDocument();
      const playerRoot = container.querySelector('[data-fullscreen="true"]');
      expect(playerRoot).not.toBeNull();
    });
  });

  it('renders Voir la video shortcuts in SalesTable, CashSessionsTable and ExpensesTable only for linked rows', () => {
    const onOpenVideo = vi.fn();

    const ventes: Vente[] = [
      {
        sync_id: 'v-linked',
        ticket_number: 'T-001',
        total_amount: 12000,
        paid_amount: 12000,
        discount_amount: 0,
        payment_method: 'Espèces',
        created_at: '2026-12-08T10:00:00Z',
        items: [],
      },
      {
        sync_id: 'v-plain',
        ticket_number: 'T-002',
        total_amount: 5000,
        paid_amount: 5000,
        discount_amount: 0,
        payment_method: 'Espèces',
        created_at: '2026-12-08T10:05:00Z',
        items: [],
      },
    ];
    const sessions: CashRegisterSession[] = [
      {
        id: 'sess-linked',
        magasin_id: 'mag-1',
        opened_by_user_id: 'u-1',
        opened_at: '2026-12-08T08:00:00Z',
        opening_balance: 50000,
        status: 'closed',
        discrepancy: -5000,
      },
    ];
    const expenses: Decaissement[] = [
      {
        sync_id: 'dec-linked',
        title: 'Achat urgence',
        amount: 8000,
        payment_method: 'Espèces',
        date: '2026-12-08T11:00:00Z',
        created_at: '2026-12-08T11:00:00Z',
      },
    ];

    renderWithProviders(
      <>
        <SalesTable
          ventes={ventes}
          onSelect={vi.fn()}
          onShareWhatsApp={vi.fn()}
          linkedVideoEvents={{ 'v-linked': EVENT_READY }}
          onOpenVideo={onOpenVideo}
        />
        <CashSessionsTable
          history={sessions}
          isLoading={false}
          linkedVideoEvents={{ 'sess-linked': EVENT_READY }}
          onOpenVideo={onOpenVideo}
        />
        <ExpensesTable
          expenses={expenses}
          canDelete={true}
          onDelete={vi.fn()}
          linkedVideoEvents={{ 'dec-linked': EVENT_READY }}
          onOpenVideo={onOpenVideo}
        />
      </>
    );

    const videoButtons = screen.getAllByRole('button', { name: /Voir la vidéo/i });
    expect(videoButtons).toHaveLength(3);
    fireEvent.click(videoButtons[0]);
    fireEvent.click(videoButtons[1]);
    fireEvent.click(videoButtons[2]);
    expect(onOpenVideo).toHaveBeenCalledTimes(3);
  });

  it('shows a clear error state on video playback error and retries via requestClipToken', async () => {
    const tokenSpy = vi
      .spyOn(surveillanceApi, 'requestClipToken')
      .mockResolvedValueOnce({
        token: 'tok-missing',
        playback_url: '/api/v1/surveillance/events/evt-2/clip?token=tok-missing',
        expires_in: 300,
      })
      .mockResolvedValueOnce({
        token: 'tok-recovered',
        playback_url: '/api/v1/surveillance/events/evt-2/clip?token=tok-recovered',
        expires_in: 300,
      });

    const { container } = renderWithProviders(<ClipVideoPlayer event={EVENT_READY} />);

    const videoEl = await waitFor(() => {
      const el = container.querySelector('video');
      expect(el).not.toBeNull();
      return el!;
    });

    fireEvent.error(videoEl);

    expect(await screen.findByText('Impossible de lire ce clip vidéo')).toBeInTheDocument();
    expect(container.querySelector('video')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /Réessayer/i }));

    await waitFor(() => {
      expect(tokenSpy).toHaveBeenCalledTimes(2);
      const recoveredVideo = container.querySelector('video');
      expect(recoveredVideo).not.toBeNull();
      expect(recoveredVideo?.getAttribute('src')).toBe(
        '/api/v1/surveillance/events/evt-2/clip?token=tok-recovered'
      );
    });
  });

  it('maps all canonical POS/Edge and legacy event types without duplicate filter labels', () => {
    const labels = Object.values(EVENT_TYPE_LABELS);
    expect(new Set(labels).size).toBe(labels.length);

    expect(formatEventType('high_discount')).toBe('Remise élevée');
    expect(formatEventType('after_hours_sale')).toBe('Vente hors horaires');
    expect(formatEventType('sale_cancelled')).toBe('Vente annulée');
    expect(formatEventType('after_hours_cash_open')).toBe('Ouverture caisse hors horaires');
    expect(formatEventType('after_hours_expense')).toBe('Décaissement hors horaires');
    expect(formatEventType('intrusion')).toBe('Intrusion zone sensible');
    expect(formatEventType('sale_discount_high')).toBe('Remise élevée');
    expect(formatEventType('decaissement')).toBe('Décaissement');
  });
});
