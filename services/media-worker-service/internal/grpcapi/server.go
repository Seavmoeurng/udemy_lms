package grpcapi

import (
	"context"
	"path/filepath"
	"strings"
	"time"

	"github.com/google/uuid"
	mediav1 "github.com/udemy-lms/media-worker-service/gen/media/v1"
	"github.com/udemy-lms/media-worker-service/internal/hls"
	"github.com/udemy-lms/media-worker-service/internal/storage"
	"github.com/udemy-lms/media-worker-service/internal/store"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
)

const presignTTL = 15 * time.Minute

type MediaServer struct {
	mediav1.UnimplementedMediaServiceServer
	storage *storage.MinIOStorage
	store   *store.RedisStore
	signer  *hls.Signer
}

func NewMediaServer(storage *storage.MinIOStorage, store *store.RedisStore, signer *hls.Signer) *MediaServer {
	return &MediaServer{
		storage: storage,
		store:   store,
		signer:  signer,
	}
}

func (s *MediaServer) RequestUploadUrl(ctx context.Context, req *mediav1.UploadUrlRequest) (*mediav1.UploadUrlResponse, error) {
	mediaID := uuid.NewString()
	bucket := s.storage.RawBucket
	ext := strings.ToLower(filepath.Ext(req.GetFileName()))
	if ext == "" {
		ext = ".mp4"
	}
	objectKey := mediaID + ext

	if req.GetAssetType() == mediav1.AssetType_ASSET_TYPE_THUMBNAIL {
		bucket = s.storage.ThumbBucket
	}

	uploadURL, err := s.storage.PresignPut(ctx, bucket, objectKey, presignTTL)
	if err != nil {
		return nil, status.Errorf(codes.Internal, "failed to generate pre-signed upload URL: %v", err)
	}

	_ = s.store.SetAsset(ctx, store.AssetMetadata{
		MediaID:   mediaID,
		Status:    "PENDING",
		ObjectKey: objectKey,
	})

	return &mediav1.UploadUrlResponse{
		MediaAssetId:     mediaID,
		UploadUrl:        uploadURL,
		ObjectKey:        objectKey,
		Bucket:           bucket,
		ExpiresInSeconds: int64(presignTTL.Seconds()),
	}, nil
}

func (s *MediaServer) GetSignedStreamUrl(ctx context.Context, req *mediav1.StreamUrlRequest) (*mediav1.StreamUrlResponse, error) {
	mediaID := strings.TrimSpace(req.GetMediaAssetId())
	objectKey := strings.TrimSpace(req.GetHlsManifestKey())
	if objectKey == "" {
		if mediaID == "" {
			return nil, status.Error(codes.InvalidArgument, "media_asset_id or hls_manifest_key is required")
		}
		objectKey = mediaID + "/" + hls.MasterPlaylist
	}
	objectKey = strings.TrimPrefix(objectKey, s.storage.HLSBucket+"/")
	keyMediaID, playlist, _ := strings.Cut(objectKey, "/")
	if !hls.ValidPlaylistPath(playlist) {
		return nil, status.Error(codes.InvalidArgument, "hls_manifest_key must look like <media_id>/master.m3u8")
	}

	if _, err := s.storage.StatObject(ctx, s.storage.HLSBucket, objectKey); err != nil {
		return nil, status.Errorf(codes.NotFound, "HLS manifest %s not found: %v", objectKey, err)
	}

	signedURL := s.signer.PlaylistURL(keyMediaID, playlist, time.Now().Add(hls.StreamTTL))

	var durationSec int32
	transStatus := mediav1.TranscodingStatus_TRANSCODING_STATUS_READY
	if mediaID != "" {
		if meta, err := s.store.GetAsset(ctx, mediaID); err == nil && meta != nil {
			durationSec = meta.DurationSec
		}
	}

	return &mediav1.StreamUrlResponse{
		SignedStreamUrl:   signedURL,
		ExpiresInSeconds:  int64(hls.StreamTTL.Seconds()),
		TranscodingStatus: transStatus,
		DurationSeconds:   durationSec,
	}, nil
}

func (s *MediaServer) TrackWatchHeartbeat(ctx context.Context, req *mediav1.WatchHeartbeatRequest) (*mediav1.WatchHeartbeatResponse, error) {
	if req.GetUserId() == "" || req.GetLectureId() == "" {
		return nil, status.Error(codes.InvalidArgument, "user_id and lecture_id are required")
	}

	var pct float64
	if req.GetDurationSeconds() > 0 {
		pct = (float64(req.GetPositionSeconds()) / float64(req.GetDurationSeconds())) * 100.0
		if pct > 100.0 {
			pct = 100.0
		}
		if pct < 0.0 {
			pct = 0.0
		}
	}
	completed := pct >= 90.0

	if err := s.store.SaveHeartbeat(ctx, store.WatchHeartbeat{
		UserID:               req.GetUserId(),
		CourseID:             req.GetCourseId(),
		LectureID:            req.GetLectureId(),
		LastPositionSeconds:  req.GetPositionSeconds(),
		DurationSeconds:      req.GetDurationSeconds(),
		CompletionPercentage: pct,
		LectureCompleted:     completed,
	}); err != nil {
		return nil, status.Errorf(codes.Internal, "failed to persist watch heartbeat: %v", err)
	}

	return &mediav1.WatchHeartbeatResponse{
		Accepted:             true,
		LastPositionSeconds:  req.GetPositionSeconds(),
		CompletionPercentage: pct,
		LectureCompleted:     completed,
	}, nil
}
