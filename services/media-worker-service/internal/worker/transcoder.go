package worker

import (
	"context"
	"fmt"
	"log"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"

	"github.com/udemy-lms/media-worker-service/internal/queue"
	"github.com/udemy-lms/media-worker-service/internal/storage"
	"github.com/udemy-lms/media-worker-service/internal/store"
)

type Transcoder struct {
	storage *storage.MinIOStorage
	queue   *queue.RabbitClient
	store   *store.RedisStore
}

func NewTranscoder(storage *storage.MinIOStorage, queue *queue.RabbitClient, store *store.RedisStore) *Transcoder {
	return &Transcoder{
		storage: storage,
		queue:   queue,
		store:   store,
	}
}

func (t *Transcoder) Start(ctx context.Context) {
	go t.queue.ConsumeTranscodeQueue(ctx, t.HandleVideoUploaded)
}

func (t *Transcoder) HandleVideoUploaded(ctx context.Context, evt queue.VideoUploadedEvent) error {
	mediaID := strings.TrimSpace(evt.MediaID)
	objectKey := strings.TrimSpace(evt.ObjectKey)
	if mediaID == "" {
		return fmt.Errorf("missing media_id")
	}
	if objectKey == "" {
		objectKey = mediaID + ".mp4"
	}

	_ = t.store.SetAsset(ctx, store.AssetMetadata{
		MediaID:   mediaID,
		Status:    "PROCESSING",
		ObjectKey: objectKey,
	})

	workDir := filepath.Join(os.TempDir(), mediaID)
	if err := os.MkdirAll(workDir, 0o755); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return err
	}
	defer func() {
		if rmErr := os.RemoveAll(workDir); rmErr != nil {
			log.Printf("[media-worker-service] cleanup warning for %s: %v", workDir, rmErr)
		}
	}()

	inputPath := filepath.Join(workDir, "input.mp4")
	if err := t.storage.DownloadToFile(ctx, t.storage.RawBucket, objectKey, inputPath); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return fmt.Errorf("download raw video: %w", err)
	}

	durationSec, err := probeDurationSeconds(ctx, inputPath)
	if err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return fmt.Errorf("probe duration: %w", err)
	}
	hasAudio := probeHasAudio(ctx, inputPath)

	hlsDir := filepath.Join(workDir, "hls")
	dir720 := filepath.Join(hlsDir, "720p")
	dir480 := filepath.Join(hlsDir, "480p")
	if err := os.MkdirAll(dir720, 0o755); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return err
	}
	if err := os.MkdirAll(dir480, 0o755); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return err
	}

	if err := transcodeAdaptiveHLS(ctx, inputPath, dir720, dir480, hasAudio); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return fmt.Errorf("ffmpeg transcode: %w", err)
	}

	masterPlaylist := "#EXTM3U\n" +
		"#EXT-X-VERSION:3\n" +
		"#EXT-X-STREAM-INF:BANDWIDTH=2628000,RESOLUTION=1280x720\n" +
		"720p/index.m3u8\n" +
		"#EXT-X-STREAM-INF:BANDWIDTH=1296000,RESOLUTION=854x480\n" +
		"480p/index.m3u8\n"
	if err := os.WriteFile(filepath.Join(hlsDir, "master.m3u8"), []byte(masterPlaylist), 0o644); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return fmt.Errorf("write master.m3u8: %w", err)
	}

	if err := t.storage.UploadDirectory(ctx, t.storage.HLSBucket, mediaID, hlsDir); err != nil {
		t.markFailed(ctx, mediaID, objectKey, err)
		return fmt.Errorf("upload HLS directory: %w", err)
	}

	hlsURL := t.storage.PublicHLSURL(mediaID)
	_ = t.store.SetAsset(ctx, store.AssetMetadata{
		MediaID:     mediaID,
		Status:      "READY",
		ObjectKey:   objectKey,
		HLSURL:      hlsURL,
		DurationSec: durationSec,
	})

	if err := t.queue.PublishMediaTranscoded(ctx, mediaID, hlsURL, durationSec); err != nil {
		return fmt.Errorf("publish MediaTranscoded: %w", err)
	}

	log.Printf("[media-worker-service] transcoded media_id=%s duration=%ds -> %s", mediaID, durationSec, hlsURL)
	return nil
}

func (t *Transcoder) markFailed(ctx context.Context, mediaID, objectKey string, err error) {
	_ = t.store.SetAsset(ctx, store.AssetMetadata{
		MediaID:   mediaID,
		Status:    "FAILED",
		ObjectKey: objectKey,
		Error:     err.Error(),
	})
}

func probeDurationSeconds(ctx context.Context, inputPath string) (int32, error) {
	cmd := exec.CommandContext(
		ctx,
		"ffprobe",
		"-v", "error",
		"-show_entries", "format=duration",
		"-of", "default=noprint_wrappers=1:nokey=1",
		inputPath,
	)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return 0, fmt.Errorf("ffprobe failed: %v (%s)", err, strings.TrimSpace(string(out)))
	}
	raw := strings.TrimSpace(string(out))
	secs, err := strconv.ParseFloat(raw, 64)
	if err != nil {
		return 0, fmt.Errorf("parse duration %q: %w", raw, err)
	}
	if secs < 0 {
		secs = 0
	}
	return int32(math.Round(secs)), nil
}

func probeHasAudio(ctx context.Context, inputPath string) bool {
	cmd := exec.CommandContext(
		ctx,
		"ffprobe",
		"-v", "error",
		"-select_streams", "a",
		"-show_entries", "stream=index",
		"-of", "csv=p=0",
		inputPath,
	)
	out, err := cmd.Output()
	if err != nil {
		return false
	}
	return strings.TrimSpace(string(out)) != ""
}

func transcodeAdaptiveHLS(ctx context.Context, inputPath, dir720, dir480 string, hasAudio bool) error {
	args := []string{"-y", "-i", inputPath}

	// 720p rendition
	args = append(args,
		"-map", "0:v:0",
	)
	if hasAudio {
		args = append(args, "-map", "0:a:0", "-c:a", "aac", "-b:a", "128k", "-ac", "2")
	}
	args = append(args,
		"-vf", "scale=-2:720",
		"-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main",
		"-b:v", "2500k", "-maxrate", "2675k", "-bufsize", "3750k",
		"-g", "48", "-keyint_min", "48", "-sc_threshold", "0",
		"-f", "hls", "-hls_time", "4", "-hls_playlist_type", "vod",
		"-hls_segment_filename", filepath.Join(dir720, "seg_%03d.ts"),
		filepath.Join(dir720, "index.m3u8"),
	)

	// 480p rendition
	args = append(args,
		"-map", "0:v:0",
	)
	if hasAudio {
		args = append(args, "-map", "0:a:0", "-c:a", "aac", "-b:a", "96k", "-ac", "2")
	}
	args = append(args,
		"-vf", "scale=-2:480",
		"-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main",
		"-b:v", "1200k", "-maxrate", "1300k", "-bufsize", "1800k",
		"-g", "48", "-keyint_min", "48", "-sc_threshold", "0",
		"-f", "hls", "-hls_time", "4", "-hls_playlist_type", "vod",
		"-hls_segment_filename", filepath.Join(dir480, "seg_%03d.ts"),
		filepath.Join(dir480, "index.m3u8"),
	)

	cmd := exec.CommandContext(ctx, "ffmpeg", args...)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%v: %s", err, strings.TrimSpace(string(out)))
	}
	return nil
}
