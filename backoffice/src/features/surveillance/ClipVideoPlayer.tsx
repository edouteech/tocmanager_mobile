import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Clock, Loader2, Maximize2, Minimize2, RefreshCw, Upload, Video } from 'lucide-react';
import { surveillanceApi } from '../../lib/api';
import { VideoEvent } from '../../types';
import { CLIP_STATUS_LABELS, formatVideoOffset, resolvePlaybackUrl } from './surveillanceLabels';
export { resolvePlaybackUrl };

interface ClipVideoPlayerProps {
  event: VideoEvent;
  onUploadTestClip?: (eventId: string, file: File) => void;
  isUploading?: boolean;
}

const TOKEN_STALE_MS = 60_000;

export const ClipVideoPlayer: React.FC<ClipVideoPlayerProps> = ({
  event,
  onUploadTestClip,
  isUploading = false,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const didInitialSeekRef = useRef<string | null>(null);
  const [isFallbackFullscreen, setIsFallbackFullscreen] = useState(false);
  const [isNativeFullscreen, setIsNativeFullscreen] = useState(false);
  const [playbackError, setPlaybackError] = useState(false);

  const isClipReady = event.clip_status === 'ready';

  const tokenQuery = useQuery({
    queryKey: ['clip-playback-token', event.id],
    queryFn: () => surveillanceApi.requestClipToken(event.id),
    enabled: isClipReady,
    staleTime: TOKEN_STALE_MS,
  });

  const playbackUrl = tokenQuery.data ? resolvePlaybackUrl(tokenQuery.data.playback_url) : null;
  const seekOffset = tokenQuery.data?.seek_offset_seconds ?? event.alert_offset_seconds ?? null;
  const offsetLabel = formatVideoOffset(seekOffset);

  const seekToAlertTimestamp = () => {
    if (videoRef.current && seekOffset !== null && seekOffset > 0) {
      videoRef.current.currentTime = seekOffset;
    }
  };

  useEffect(() => {
    setPlaybackError(false);
    didInitialSeekRef.current = null;
  }, [event.id, playbackUrl]);

  const handleRetryPlayback = () => {
    setPlaybackError(false);
    tokenQuery.refetch();
  };

  useEffect(() => {
    const onFullscreenChange = () => {
      setIsNativeFullscreen(Boolean(document.fullscreenElement));
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isFallbackFullscreen) {
        setIsFallbackFullscreen(false);
      }
    };
    document.addEventListener('fullscreenchange', onFullscreenChange);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('fullscreenchange', onFullscreenChange);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isFallbackFullscreen]);

  const isFullscreen = isNativeFullscreen || isFallbackFullscreen;

  const toggleFullscreen = async () => {
    if (document.fullscreenElement) {
      await document.exitFullscreen?.();
      setIsFallbackFullscreen(false);
      return;
    }
    if (isFallbackFullscreen) {
      setIsFallbackFullscreen(false);
      return;
    }
    const el = containerRef.current;
    if (el && typeof el.requestFullscreen === 'function') {
      try {
        await el.requestFullscreen();
        return;
      } catch {
        setIsFallbackFullscreen(true);
        return;
      }
    }
    setIsFallbackFullscreen(true);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (file && onUploadTestClip) {
      onUploadTestClip(event.id, file);
    }
  };

  if (!isClipReady) {
    const statusLabel = CLIP_STATUS_LABELS[event.clip_status] || 'Clip en cours de préparation.';
    const isClipUnavailable = event.clip_status === 'expired' || event.clip_status === 'failed';
    const isActiveWork = event.clip_status === 'uploading';

    return (
      <div className="rounded-2xl border border-[#E8EFF5] dark:border-dark-600 bg-[#F8FBFD] dark:bg-dark-800/70 p-6 flex flex-col items-center text-center gap-3">
        <div
          className={`w-11 h-11 rounded-2xl flex items-center justify-center ${
            isClipUnavailable
              ? 'bg-rose-50 dark:bg-rose-950/30 text-rose-500'
              : 'bg-[#E8F5FD] dark:bg-[#29ABE2]/15 text-[#29ABE2]'
          }`}
        >
          {isClipUnavailable ? <AlertTriangle className="w-5 h-5" /> : isActiveWork ? <Loader2 className="w-5 h-5 animate-spin" /> : <Clock className="w-5 h-5" />}
        </div>
        <div>
          <p className="text-sm font-bold text-[#1C2B3A] dark:text-white">
            Clip vidéo indisponible pour le moment
          </p>
          <p className="text-xs text-[#5A7184] dark:text-slate-400 mt-1">{statusLabel}</p>
        </div>
        {onUploadTestClip && (
          <div className="pt-1">
            <input
              ref={fileInputRef}
              type="file"
              accept="video/mp4"
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              disabled={isUploading}
              onClick={() => fileInputRef.current?.click()}
              className="btn-toc-secondary text-xs py-1.5 px-3 inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{isUploading ? 'Import en cours...' : 'Importer un clip MP4 de test'}</span>
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      data-fullscreen={isFullscreen ? 'true' : 'false'}
      className={
        isFallbackFullscreen
          ? 'fixed inset-0 z-50 bg-black flex flex-col justify-center p-4'
          : 'rounded-2xl overflow-hidden bg-slate-950 border border-slate-800'
      }
    >
      <div className="flex items-center justify-between px-3 py-2 bg-slate-900/90 text-white text-xs gap-2">
        <div className="flex items-center gap-2 font-semibold min-w-0">
          <Video className="w-4 h-4 text-[#29ABE2] shrink-0" />
          <span className="truncate">{event.camera_name || 'Clip événement'}</span>
          {offsetLabel && (
            <button
              type="button"
              onClick={seekToAlertTimestamp}
              className="px-2 py-0.5 rounded bg-[#29ABE2]/20 text-[#7AD3F6] font-mono text-[11px] hover:bg-[#29ABE2]/30 transition shrink-0"
              title="Aller au repère de l'alerte"
            >
              Repère {offsetLabel}
            </button>
          )}
        </div>
        <button
          type="button"
          onClick={toggleFullscreen}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold transition"
        >
          {isFullscreen ? (
            <><Minimize2 className="w-3.5 h-3.5" /><span>Quitter plein écran</span></>
          ) : (
            <><Maximize2 className="w-3.5 h-3.5" /><span>Plein écran</span></>
          )}
        </button>
      </div>

      {tokenQuery.isLoading ? (
        <div className="h-56 flex flex-col items-center justify-center gap-2 text-slate-300 text-xs">
          <Loader2 className="w-6 h-6 animate-spin text-[#29ABE2]" />
          <span>Chargement du flux sécurisé...</span>
        </div>
      ) : tokenQuery.isError || !tokenQuery.data || playbackError ? (
        <div role="alert" className="h-56 flex flex-col items-center justify-center gap-3 text-slate-200 text-xs px-6 text-center">
          <AlertTriangle className="w-6 h-6 text-amber-400" />
          <div className="space-y-1">
            <p className="font-semibold text-white">
              {playbackError ? 'Impossible de lire ce clip vidéo' : 'Impossible de récupérer le lien de lecture du clip.'}
            </p>
            {playbackError && (
              <p className="text-slate-400">
                Le fichier vidéo est introuvable (404), expiré ou dans un format non pris en charge par votre navigateur.
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={handleRetryPlayback}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Réessayer</span>
          </button>
        </div>
      ) : (
        <video
          ref={videoRef}
          src={playbackUrl ?? ''}
          controls
          playsInline
          preload="metadata"
          onLoadedMetadata={() => {
            if (
              seekOffset !== null &&
              seekOffset > 0 &&
              didInitialSeekRef.current !== event.id &&
              videoRef.current
            ) {
              videoRef.current.currentTime = seekOffset;
              didInitialSeekRef.current = event.id;
            }
          }}
          onError={() => setPlaybackError(true)}
          onLoadedData={() => setPlaybackError(false)}
          className={isFallbackFullscreen ? 'w-full max-h-[85vh] bg-black object-contain' : 'w-full max-h-72 bg-black object-contain'}
        />
      )}
    </div>
  );
};
