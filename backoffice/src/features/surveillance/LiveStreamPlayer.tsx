import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Loader2, Maximize2, Minimize2, Radio, RefreshCw, VideoOff } from 'lucide-react';
import { surveillanceApi } from '../../lib/api';
import { Camera } from '../../types';

interface LiveStreamPlayerProps {
  camera: Camera;
}

const LIVE_TOKEN_STALE_MS = 60_000;

export const LiveStreamPlayer: React.FC<LiveStreamPlayerProps> = ({ camera }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const [isFallbackFullscreen, setIsFallbackFullscreen] = useState(false);
  const [isNativeFullscreen, setIsNativeFullscreen] = useState(false);
  const [streamMode, setStreamMode] = useState<'idle' | 'webrtc' | 'hls'>('idle');

  const tokenQuery = useQuery({
    queryKey: ['surveillance-live-token', camera.id],
    queryFn: () => surveillanceApi.requestLiveToken(camera.id),
    staleTime: LIVE_TOKEN_STALE_MS,
  });

  useEffect(() => {
    const onFsChange = () => setIsNativeFullscreen(Boolean(document.fullscreenElement));
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isFallbackFullscreen) {
        setIsFallbackFullscreen(false);
      }
    };
    document.addEventListener('fullscreenchange', onFsChange);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('fullscreenchange', onFsChange);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isFallbackFullscreen]);

  useEffect(() => {
    const tokenData = tokenQuery.data;
    if (!tokenData?.live_configured) {
      setStreamMode('idle');
      return;
    }

    let cancelled = false;
    let pc: RTCPeerConnection | null = null;

    const startStream = async () => {
      if (tokenData.webrtc_url && typeof RTCPeerConnection !== 'undefined') {
        try {
          pc = new RTCPeerConnection();
          pc.addTransceiver('video', { direction: 'recvonly' });
          pc.addTransceiver('audio', { direction: 'recvonly' });
          pc.ontrack = (evt) => {
            if (!cancelled && videoRef.current && evt.streams[0]) {
              videoRef.current.srcObject = evt.streams[0];
            }
          };
          const offer = await pc.createOffer();
          await pc.setLocalDescription(offer);
          const resp = await fetch(tokenData.webrtc_url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/sdp' },
            body: offer.sdp,
          });
          if (resp.ok) {
            const answerSdp = await resp.text();
            if (!cancelled) {
              await pc.setRemoteDescription({ type: 'answer', sdp: answerSdp });
              setStreamMode('webrtc');
              return;
            }
          }
          pc.close();
          pc = null;
        } catch {
          pc?.close();
          pc = null;
        }
      }

      if (!cancelled && tokenData.hls_url) {
        setStreamMode('hls');
      }
    };

    startStream();
    return () => {
      cancelled = true;
      if (pc) pc.close();
    };
  }, [tokenQuery.data]);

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

  const tokenData = tokenQuery.data;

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
      <div className="flex items-center justify-between px-4 py-2.5 bg-slate-900/95 text-white text-xs">
        <div className="flex items-center gap-2 font-semibold min-w-0">
          <Radio className="w-4 h-4 text-[#29ABE2] shrink-0" />
          <span className="truncate">{camera.name}</span>
          <span className="text-[11px] font-mono text-slate-400">({camera.stream_key})</span>
          {streamMode !== 'idle' && (
            <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-bold uppercase">
              {streamMode}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => tokenQuery.refetch()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs"
            title="Recharger le jeton direct"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={toggleFullscreen}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold transition"
          >
            {isFullscreen ? (
              <>
                <Minimize2 className="w-3.5 h-3.5" />
                <span>Quitter plein écran</span>
              </>
            ) : (
              <>
                <Maximize2 className="w-3.5 h-3.5" />
                <span>Plein écran</span>
              </>
            )}
          </button>
        </div>
      </div>

      {tokenQuery.isLoading ? (
        <div className="h-72 flex flex-col items-center justify-center gap-2 text-slate-300 text-xs">
          <Loader2 className="w-6 h-6 animate-spin text-[#29ABE2]" />
          <span>Initialisation du flux direct sécurisé...</span>
        </div>
      ) : tokenQuery.isError || !tokenData ? (
        <div className="h-72 flex flex-col items-center justify-center gap-3 text-slate-300 text-xs px-4 text-center">
          <VideoOff className="w-7 h-7 text-rose-400" />
          <span>Accès au flux direct refusé ou indisponible.</span>
        </div>
      ) : !tokenData.live_configured || (!tokenData.webrtc_url && !tokenData.hls_url) ? (
        <div className="h-72 flex flex-col items-center justify-center gap-2 text-slate-300 text-xs px-6 text-center">
          <VideoOff className="w-7 h-7 text-[#29ABE2]" />
          <p className="font-bold text-white">Relais Direct MediaMTX non configuré sur le serveur</p>
          <p className="text-slate-400 max-w-md">
            Définissez <code className="text-slate-200">SURVEILLANCE_LIVE_WEBRTC_BASE_URL</code> ou{' '}
            <code className="text-slate-200">SURVEILLANCE_LIVE_HLS_BASE_URL</code> pour activer le visionnage en temps réel sur{' '}
            <span className="font-mono text-slate-200">{camera.stream_key}</span>.
          </p>
        </div>
      ) : (
        <video
          ref={videoRef}
          src={streamMode === 'hls' ? tokenData.hls_url || undefined : undefined}
          controls
          autoPlay
          playsInline
          muted
          className={
            isFallbackFullscreen
              ? 'w-full max-h-[85vh] bg-black object-contain'
              : 'w-full max-h-[460px] bg-black object-contain'
          }
        />
      )}
    </div>
  );
};
