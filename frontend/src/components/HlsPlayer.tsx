"use client";

import React, { useEffect, useRef, useState } from "react";
import Hls from "hls.js";
import { Maximize2, Minimize2, PlayCircle } from "lucide-react";
import { Button } from "@/components/ui/button";

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];

export function HlsPlayer({
  src,
  title,
  initialPosition = 0,
  theaterMode = false,
  onToggleTheater,
  onHeartbeat,
  onEnded,
}: {
  src: string | null;
  title: string;
  initialPosition?: number;
  theaterMode?: boolean;
  onToggleTheater?: () => void;
  onHeartbeat?: (watchedSeconds: number) => void;
  onEnded?: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const heartbeatRef = useRef(onHeartbeat);
  const endedRef = useRef(onEnded);
  const [speed, setSpeed] = useState(1);
  const [streamError, setStreamError] = useState<string | null>(null);

  useEffect(() => {
    heartbeatRef.current = onHeartbeat;
    endedRef.current = onEnded;
  }, [onHeartbeat, onEnded]);

  useEffect(() => {
    setStreamError(null);
    const video = videoRef.current;
    if (!video || !src) return;

    let hls: Hls | null = null;
    const seekInitial = () => {
      if (initialPosition > 0 && Number.isFinite(video.duration)) {
        video.currentTime = Math.min(initialPosition, Math.max(0, video.duration - 1));
      }
    };

    if (src.includes(".m3u8")) {
      if (Hls.isSupported()) {
        hls = new Hls({ enableWorker: true });
        hls.loadSource(src);
        hls.attachMedia(video);
        hls.on(Hls.Events.MANIFEST_PARSED, seekInitial);
        hls.on(Hls.Events.ERROR, (_evt, data) => {
          if (data.fatal) {
            setStreamError(
              "HLS stream segments are not hosted for this seeded sample URL. Upload a video in Instructor Studio to stream adaptive HLS."
            );
          }
        });
      } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
        video.src = src;
        video.addEventListener("loadedmetadata", seekInitial, { once: true });
      }
    } else {
      video.src = src;
      video.addEventListener("loadedmetadata", seekInitial, { once: true });
    }

    const interval = window.setInterval(() => {
      if (!video.paused && !video.ended) {
        heartbeatRef.current?.(Math.floor(video.currentTime));
      }
    }, 10000);

    return () => {
      window.clearInterval(interval);
      if (hls) {
        hls.destroy();
      }
    };
  }, [src, initialPosition]);

  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.playbackRate = speed;
    }
  }, [speed]);

  return (
    <div className="w-full bg-black text-white">
      <div
        className={`relative mx-auto w-full ${
          theaterMode ? "max-w-full" : "max-w-5xl"
        }`}
      >
        {!src || streamError ? (
          <div className="flex aspect-video w-full flex-col items-center justify-center gap-3 bg-[#1C1D1F] px-6 text-center">
            <PlayCircle className="h-14 w-14 text-[var(--udemy-purple)]" />
            <h3 className="text-lg font-bold">{title}</h3>
            <p className="max-w-lg text-sm text-neutral-300">
              {streamError ?? "Video stream URL is not available yet for this lecture."}
            </p>
            {src ? (
              <code className="max-w-full truncate rounded bg-black/50 px-3 py-1 font-mono text-xs text-neutral-400">
                {src}
              </code>
            ) : null}
          </div>
        ) : (
          <video
            ref={videoRef}
            controls
            playsInline
            onEnded={() => {
              if (videoRef.current) {
                heartbeatRef.current?.(Math.floor(videoRef.current.currentTime));
              }
              endedRef.current?.();
            }}
            onError={() =>
              setStreamError(
                "Unable to load video stream. Upload an MP4 in Instructor Studio or verify MinIO."
              )
            }
            className="aspect-video w-full bg-black"
          />
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#3E4143] bg-[#1C1D1F] px-4 py-2 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-neutral-400">Playback Speed:</span>
            {SPEEDS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSpeed(s)}
                className={`px-2 py-1 font-mono font-bold transition-colors ${
                  speed === s
                    ? "bg-[var(--udemy-purple)] text-white"
                    : "bg-[#2D2F31] text-neutral-300 hover:text-white"
                }`}
              >
                {s}x
              </button>
            ))}
          </div>

          {onToggleTheater ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onToggleTheater}
              className="text-neutral-200 hover:bg-[#2D2F31] hover:text-white"
            >
              {theaterMode ? (
                <>
                  <Minimize2 className="mr-1.5 h-3.5 w-3.5" /> Default View
                </>
              ) : (
                <>
                  <Maximize2 className="mr-1.5 h-3.5 w-3.5" /> Theater Mode
                </>
              )}
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
