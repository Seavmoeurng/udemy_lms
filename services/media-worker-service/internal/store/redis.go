package store

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
)

type AssetMetadata struct {
	MediaID     string `json:"media_id"`
	Status      string `json:"status"`
	ObjectKey   string `json:"object_key,omitempty"`
	HLSURL      string `json:"hls_url,omitempty"`
	DurationSec int32  `json:"duration_sec"`
	Error       string `json:"error,omitempty"`
	UpdatedAt   string `json:"updated_at"`
}

type WatchHeartbeat struct {
	UserID               string  `json:"user_id"`
	CourseID             string  `json:"course_id"`
	LectureID            string  `json:"lecture_id"`
	LastPositionSeconds  int32   `json:"last_position_seconds"`
	DurationSeconds      int32   `json:"duration_seconds"`
	CompletionPercentage float64 `json:"completion_percentage"`
	LectureCompleted     bool    `json:"lecture_completed"`
	UpdatedAt            string  `json:"updated_at"`
}

type RedisStore struct {
	client *redis.Client
}

func NewRedisStore(addr, password string) *RedisStore {
	client := redis.NewClient(&redis.Options{
		Addr:     addr,
		Password: password,
		DB:       0,
	})
	return &RedisStore{client: client}
}

func (s *RedisStore) Ping(ctx context.Context) error {
	return s.client.Ping(ctx).Err()
}

func (s *RedisStore) Close() error {
	return s.client.Close()
}

func assetKey(mediaID string) string {
	return fmt.Sprintf("media:asset:%s", mediaID)
}

func (s *RedisStore) SetAsset(ctx context.Context, meta AssetMetadata) error {
	meta.UpdatedAt = time.Now().UTC().Format(time.RFC3339)
	data, err := json.Marshal(meta)
	if err != nil {
		return err
	}
	return s.client.Set(ctx, assetKey(meta.MediaID), data, 30*24*time.Hour).Err()
}

func (s *RedisStore) GetAsset(ctx context.Context, mediaID string) (*AssetMetadata, error) {
	raw, err := s.client.Get(ctx, assetKey(mediaID)).Bytes()
	if err == redis.Nil {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var meta AssetMetadata
	if err := json.Unmarshal(raw, &meta); err != nil {
		return nil, err
	}
	return &meta, nil
}

func ownerKey(mediaID string) string {
	return fmt.Sprintf("media:owner:%s", mediaID)
}

// SetOwner records who requested the upload. It never expires: it guards the video.
func (s *RedisStore) SetOwner(ctx context.Context, mediaID, userID string) error {
	return s.client.Set(ctx, ownerKey(mediaID), userID, 0).Err()
}

// GetOwner returns "" when no owner was recorded.
func (s *RedisStore) GetOwner(ctx context.Context, mediaID string) (string, error) {
	owner, err := s.client.Get(ctx, ownerKey(mediaID)).Result()
	if err == redis.Nil {
		return "", nil
	}
	return owner, err
}

func (s *RedisStore) SaveHeartbeat(ctx context.Context, hb WatchHeartbeat) error {
	hb.UpdatedAt = time.Now().UTC().Format(time.RFC3339)
	data, err := json.Marshal(hb)
	if err != nil {
		return err
	}
	key := fmt.Sprintf("media:heartbeat:%s:%s", hb.UserID, hb.LectureID)
	return s.client.Set(ctx, key, data, 30*24*time.Hour).Err()
}

