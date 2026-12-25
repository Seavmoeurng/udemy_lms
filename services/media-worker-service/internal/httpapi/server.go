package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/google/uuid"
	"github.com/udemy-lms/media-worker-service/internal/auth"
	"github.com/udemy-lms/media-worker-service/internal/catalog"
	"github.com/udemy-lms/media-worker-service/internal/config"
	"github.com/udemy-lms/media-worker-service/internal/hls"
	"github.com/udemy-lms/media-worker-service/internal/queue"
	"github.com/udemy-lms/media-worker-service/internal/storage"
	"github.com/udemy-lms/media-worker-service/internal/store"
)

const presignTTL = 15 * time.Minute

type Server struct {
	cfg     config.Config
	storage *storage.MinIOStorage
	queue   *queue.RabbitClient
	store   *store.RedisStore
	signer  *hls.Signer
	catalog *catalog.Client
	owners  ownerStore
}

type problemDetails struct {
	Type     string `json:"type"`
	Title    string `json:"title"`
	Status   int    `json:"status"`
	Detail   string `json:"detail"`
	Instance string `json:"instance"`
}

func NewServer(cfg config.Config, storage *storage.MinIOStorage, queue *queue.RabbitClient, store *store.RedisStore, signer *hls.Signer) *Server {
	return &Server{
		cfg:     cfg,
		storage: storage,
		queue:   queue,
		store:   store,
		signer:  signer,
		catalog: catalog.NewClient(cfg.CatalogServiceURL),
		owners:  store,
	}
}

func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", s.handleHealth)
	mux.HandleFunc("/api/v1/media/presign-upload", s.handlePresignUpload)
	mux.HandleFunc("/api/v1/media/", s.handleMediaSubroutes)
	mux.HandleFunc("/api/v1/lectures/", s.handleLectureStreamURL)
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		writeProblem(w, http.StatusNotFound, "Not Found", fmt.Sprintf("Route %s %s was not found on media-worker-service.", r.Method, r.URL.Path), r.URL.Path)
	})
	return mux
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}

func writeProblem(w http.ResponseWriter, status int, title, detail, instance string) {
	w.Header().Set("Content-Type", "application/problem+json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(problemDetails{
		Type:     fmt.Sprintf("https://httpstatuses.com/%d", status),
		Title:    title,
		Status:   status,
		Detail:   detail,
		Instance: instance,
	})
}

func (s *Server) authenticate(w http.ResponseWriter, r *http.Request, allowedRoles ...string) (auth.Claims, bool) {
	claims, err := auth.ParseBearerToken(r.Header.Get("Authorization"), s.cfg.JWTAccessSecret)
	if err != nil {
		writeProblem(w, http.StatusUnauthorized, "Unauthorized", err.Error(), r.URL.Path)
		return auth.Claims{}, false
	}
	if len(allowedRoles) > 0 {
		matched := false
		for _, role := range allowedRoles {
			if claims.Role == role {
				matched = true
				break
			}
		}
		if !matched {
			writeProblem(w, http.StatusForbidden, "Forbidden", "Insufficient role permissions for this operation.", r.URL.Path)
			return auth.Claims{}, false
		}
	}
	return claims, true
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		writeProblem(w, http.StatusMethodNotAllowed, "Method Not Allowed", "Only GET and HEAD are supported on /health.", r.URL.Path)
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
	defer cancel()

	if err := s.storage.HealthCheck(ctx); err != nil {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", fmt.Sprintf("MinIO health check failed: %v", err), r.URL.Path)
		return
	}
	if err := s.store.Ping(ctx); err != nil {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", fmt.Sprintf("Redis health check failed: %v", err), r.URL.Path)
		return
	}

	rabbitState := "disconnected"
	if s.queue.IsConnected() {
		rabbitState = "connected"
	}

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	if r.Method == http.MethodHead {
		return
	}
	_ = json.NewEncoder(w).Encode(map[string]string{
		"status":    "ok",
		"service":   "media-worker-service",
		"grpc_port": s.cfg.GRPCPort,
		"http_port": s.cfg.HTTPPort,
		"minio":     "connected",
		"redis":     "connected",
		"rabbitmq":  rabbitState,
		"timestamp": time.Now().UTC().Format(time.RFC3339),
	})
}

func (s *Server) handlePresignUpload(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeProblem(w, http.StatusMethodNotAllowed, "Method Not Allowed", "Use POST for /api/v1/media/presign-upload.", r.URL.Path)
		return
	}
	claims, ok := s.authenticate(w, r, "INSTRUCTOR")
	if !ok {
		return
	}

	mediaID := uuid.NewString()
	objectKey := mediaID + ".mp4"
	uploadURL, err := s.storage.PresignPut(r.Context(), s.storage.RawBucket, objectKey, presignTTL)
	if err != nil {
		writeProblem(w, http.StatusInternalServerError, "Internal Server Error", fmt.Sprintf("Failed to create pre-signed URL: %v", err), r.URL.Path)
		return
	}

	if err := s.owners.SetOwner(r.Context(), mediaID, claims.UserID); err != nil {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", "Could not register the upload.", r.URL.Path)
		return
	}
	_ = s.store.SetAsset(r.Context(), store.AssetMetadata{
		MediaID:   mediaID,
		Status:    "PENDING",
		ObjectKey: objectKey,
	})

	writeJSON(w, http.StatusOK, map[string]any{
		"media_id":           mediaID,
		"upload_url":         uploadURL,
		"object_key":         objectKey,
		"bucket":             s.storage.RawBucket,
		"expires_in_seconds": int64(presignTTL.Seconds()),
	})
}

func (s *Server) handleMediaSubroutes(w http.ResponseWriter, r *http.Request) {
	trimmed := strings.TrimPrefix(r.URL.Path, "/api/v1/media/")
	if strings.HasSuffix(trimmed, "/done") && r.Method == http.MethodPost {
		mediaID := strings.TrimSuffix(trimmed, "/done")
		mediaID = strings.Trim(mediaID, "/")
		if mediaID == "" || strings.Contains(mediaID, "/") {
			writeProblem(w, http.StatusBadRequest, "Bad Request", "Invalid media ID in path.", r.URL.Path)
			return
		}
		s.handleUploadDone(w, r, mediaID)
		return
	}

	if strings.HasSuffix(trimmed, "/stream-url") && r.Method == http.MethodGet {
		mediaID := strings.TrimSuffix(trimmed, "/stream-url")
		mediaID = strings.Trim(mediaID, "/")
		s.serveSignedStreamURL(w, r, mediaID)
		return
	}

	if mediaID, playlist, ok := strings.Cut(trimmed, "/hls/"); ok && r.Method == http.MethodGet {
		s.serveSignedPlaylist(w, r, mediaID, playlist)
		return
	}

	writeProblem(w, http.StatusNotFound, "Not Found", fmt.Sprintf("Route %s %s was not found.", r.Method, r.URL.Path), r.URL.Path)
}

func (s *Server) handleUploadDone(w http.ResponseWriter, r *http.Request, mediaID string) {
	claims, ok := s.authenticate(w, r, "INSTRUCTOR", "ADMIN")
	if !ok {
		return
	}

	if _, err := uuid.Parse(mediaID); err != nil {
		writeProblem(w, http.StatusBadRequest, "Bad Request", "media_id must be a valid UUID.", r.URL.Path)
		return
	}

	var body struct {
		ObjectKey string `json:"object_key"`
	}
	raw, _ := io.ReadAll(io.LimitReader(r.Body, 4096))
	if len(strings.TrimSpace(string(raw))) > 0 {
		if err := json.Unmarshal(raw, &body); err != nil {
			writeProblem(w, http.StatusBadRequest, "Bad Request", "Invalid JSON body.", r.URL.Path)
			return
		}
	}

	objectKey := strings.TrimSpace(body.ObjectKey)
	if objectKey == "" {
		objectKey = mediaID + ".mp4"
	}
	objectKey = strings.TrimPrefix(objectKey, s.storage.RawBucket+"/")

	allowed, err := s.canPublishUpload(r.Context(), claims, mediaID, objectKey)
	if err != nil {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", "Could not check who owns this video.", r.URL.Path)
		return
	}
	if !allowed {
		writeProblem(w, http.StatusForbidden, "Forbidden", "You do not own this video.", r.URL.Path)
		return
	}

	if _, err := s.storage.StatObject(r.Context(), s.storage.RawBucket, objectKey); err != nil {
		writeProblem(w, http.StatusNotFound, "Not Found", fmt.Sprintf("Uploaded video %s/%s was not found in MinIO.", s.storage.RawBucket, objectKey), r.URL.Path)
		return
	}

	if err := s.queue.PublishVideoUploaded(r.Context(), mediaID, objectKey); err != nil {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", fmt.Sprintf("Failed to enqueue transcode job: %v", err), r.URL.Path)
		return
	}

	_ = s.store.SetAsset(r.Context(), store.AssetMetadata{
		MediaID:   mediaID,
		Status:    "QUEUED",
		ObjectKey: objectKey,
	})

	writeJSON(w, http.StatusAccepted, map[string]string{
		"status":     "queued",
		"media_id":   mediaID,
		"object_key": objectKey,
	})
}

func (s *Server) handleLectureStreamURL(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		writeProblem(w, http.StatusMethodNotAllowed, "Method Not Allowed", "Use GET for stream-url.", r.URL.Path)
		return
	}
	trimmed := strings.TrimPrefix(r.URL.Path, "/api/v1/lectures/")
	if !strings.HasSuffix(trimmed, "/stream-url") {
		writeProblem(w, http.StatusNotFound, "Not Found", "Route not found.", r.URL.Path)
		return
	}
	mediaID := strings.Trim(strings.TrimSuffix(trimmed, "/stream-url"), "/")
	s.serveSignedStreamURL(w, r, mediaID)
}

// authorizeStream lets through free previews, the owning instructor and admins. Enrolled
// students get their URLs from learning-engagement-service (GET /courses/{id}/learn),
// which checks the enrollment and calls GetSignedStreamUrl over gRPC.
func (s *Server) authorizeStream(w http.ResponseWriter, r *http.Request, mediaID string) bool {
	claims, authErr := auth.ParseBearerToken(r.Header.Get("Authorization"), s.cfg.JWTAccessSecret)
	if authErr == nil && claims.Role == "ADMIN" {
		return true
	}

	access, err := s.catalog.MediaAccess(r.Context(), mediaID)
	if err != nil && !errors.Is(err, catalog.ErrNotFound) {
		writeProblem(w, http.StatusServiceUnavailable, "Service Unavailable", "Could not check access to this video.", r.URL.Path)
		return false
	}
	if err == nil && access.IsPublic {
		return true
	}
	if authErr != nil {
		writeProblem(w, http.StatusUnauthorized, "Unauthorized", authErr.Error(), r.URL.Path)
		return false
	}
	if claims.Role == "INSTRUCTOR" && access.HasInstructor(claims.UserID) {
		return true
	}
	writeProblem(w, http.StatusForbidden, "Forbidden", "You do not have access to this video. Enrolled students can watch it in the course player.", r.URL.Path)
	return false
}

func (s *Server) serveSignedStreamURL(w http.ResponseWriter, r *http.Request, mediaID string) {
	if _, err := uuid.Parse(mediaID); err != nil {
		writeProblem(w, http.StatusBadRequest, "Bad Request", "media_id must be a valid UUID.", r.URL.Path)
		return
	}
	if !s.authorizeStream(w, r, mediaID) {
		return
	}

	manifestKey := mediaID + "/" + hls.MasterPlaylist
	if _, err := s.storage.StatObject(r.Context(), s.storage.HLSBucket, manifestKey); err != nil {
		writeProblem(w, http.StatusNotFound, "Not Found", fmt.Sprintf("HLS stream for media %s is not ready or does not exist.", mediaID), r.URL.Path)
		return
	}

	signedURL := s.signer.PlaylistURL(mediaID, hls.MasterPlaylist, time.Now().Add(hls.StreamTTL))

	var durationSec int32
	assetStatus := "READY"
	if meta, err := s.store.GetAsset(r.Context(), mediaID); err == nil && meta != nil {
		durationSec = meta.DurationSec
		if meta.Status != "" {
			assetStatus = meta.Status
		}
	}

	writeJSON(w, http.StatusOK, map[string]any{
		"media_id":           mediaID,
		"stream_url":         signedURL,
		"expires_in_seconds": int64(hls.StreamTTL.Seconds()),
		"duration_sec":       durationSec,
		"status":             assetStatus,
	})
}

// serveSignedPlaylist returns a playlist whose child playlists and segments are all signed.
func (s *Server) serveSignedPlaylist(w http.ResponseWriter, r *http.Request, mediaID, playlist string) {
	if _, err := uuid.Parse(mediaID); err != nil || !hls.ValidPlaylistPath(playlist) {
		writeProblem(w, http.StatusBadRequest, "Bad Request", "Invalid media ID or playlist path.", r.URL.Path)
		return
	}

	query := r.URL.Query()
	expires, ok := s.signer.Verify(mediaID, query.Get("expires"), query.Get("signature"), time.Now())
	if !ok {
		writeProblem(w, http.StatusForbidden, "Forbidden", "Stream URL signature is invalid or has expired.", r.URL.Path)
		return
	}

	raw, err := s.storage.ReadObject(r.Context(), s.storage.HLSBucket, mediaID+"/"+playlist)
	if err != nil {
		writeProblem(w, http.StatusNotFound, "Not Found", fmt.Sprintf("Playlist %s for media %s was not found.", playlist, mediaID), r.URL.Path)
		return
	}

	ttl := max(time.Until(expires), time.Second)
	body, err := s.signer.Rewrite(string(raw), mediaID, playlist, expires, func(relPath string) (string, error) {
		return s.storage.PresignGet(r.Context(), s.storage.HLSBucket, mediaID+"/"+relPath, ttl)
	})
	if err != nil {
		writeProblem(w, http.StatusInternalServerError, "Internal Server Error", fmt.Sprintf("Failed to sign playlist: %v", err), r.URL.Path)
		return
	}

	w.Header().Set("Content-Type", "application/vnd.apple.mpegurl")
	w.Header().Set("Cache-Control", "private, no-store")
	_, _ = io.WriteString(w, body)
}
