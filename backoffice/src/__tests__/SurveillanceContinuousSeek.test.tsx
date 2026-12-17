import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ClipVideoPlayer } from '../features/surveillance/ClipVideoPlayer';
import { formatVideoOffset } from '../features/surveillance/surveillanceLabels';
import { VideoEventDetailDrawer } from '../features/surveillance/VideoEventDetailDrawer';
import { DensityProvider } from '../context/DensityContext';
import { ToastProvider } from '../context/ToastContext';
import { surveillanceApi } from '../lib/api';
import { VideoEvent } from '../types';

const EVENT_RECORDING: VideoEvent = {
  id: 'evt-rec-1',
  boutique_id: 'btq-1',
  magasin_id: 'mag-1',
  magasin_name: 'Akpakpa',
  camera_id: 'cam-1',
  camera_name: 'Caisse 1',
  source: 'edge',
  event_type: 'drawer_open',
  severity: 'high',
  started_at: '2026-12-17T10:02:05Z',
  ended_at: '2026-12-17T10:02:10Z',
  metadata_json: {},
  clip_status: 'ready',
  recording_id: 'rec-1',
  alert_timestamp: '2026-12-17T10:02:05Z',
  alert_offset_seconds: 125,
  review_status: 'pending',
  created_at: '2026-12-17T10:02:05Z',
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

describe('TOC-062 Continuous recording timestamp seeking', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('formats video offset timestamps cleanly', () => {
    expect(formatVideoOffset(null)).toBeNull();
    expect(formatVideoOffset(-1)).toBeNull();
    expect(formatVideoOffset(0)).toBe('00:00');
    expect(formatVideoOffset(125)).toBe('02:05');
    expect(formatVideoOffset(3665)).toBe('01:01:05');
  });

  it('seeks HTML5 video element to alert offset on loadedmetadata and on Repere button click', async () => {
    vi.spyOn(surveillanceApi, 'requestClipToken').mockResolvedValue({
      token: 'tok-rec',
      playback_url: '/api/v1/surveillance/events/evt-rec-1/clip?token=tok-rec',
      expires_in: 300,
      seek_offset_seconds: 125,
      recording_id: 'rec-1',
      playback_mode: 'recording',
    });

    const { container } = renderWithProviders(<ClipVideoPlayer event={EVENT_RECORDING} />);

    const videoEl = await waitFor(() => {
      const el = container.querySelector('video') as HTMLVideoElement | null;
      expect(el).not.toBeNull();
      return el!;
    });

    fireEvent.loadedMetadata(videoEl);
    expect(videoEl.currentTime).toBe(125);

    videoEl.currentTime = 10;
    const seekBtn = screen.getByRole('button', { name: /Repère 02:05/i });
    fireEvent.click(seekBtn);
    expect(videoEl.currentTime).toBe(125);
  });

  it('displays video offset metadata inside VideoEventDetailDrawer', async () => {
    vi.spyOn(surveillanceApi, 'requestClipToken').mockResolvedValue({
      token: 'tok-rec',
      playback_url: '/api/v1/surveillance/events/evt-rec-1/clip?token=tok-rec',
      expires_in: 300,
      seek_offset_seconds: 125,
      recording_id: 'rec-1',
      playback_mode: 'recording',
    });

    renderWithProviders(<VideoEventDetailDrawer event={EVENT_RECORDING} onClose={vi.fn()} />);
    expect(await screen.findByText('Repère vidéo')).toBeInTheDocument();
    expect(screen.getAllByText('02:05').length).toBeGreaterThanOrEqual(1);
  });
});
