package storage

import (
	"context"
	"fmt"
	"io"
	"io/fs"
	"net/http"
	"net/url"
	"path/filepath"
	"strings"
	"time"

	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
	"github.com/udemy-lms/media-worker-service/internal/config"
)

type MinIOStorage struct {
	internal       *minio.Client
	presign        *minio.Client
	internalBase   string
	publicEndpoint string
	RawBucket      string
	HLSBucket      string
	ThumbBucket    string
}

func NewMinIOStorage(cfg config.Config) (*MinIOStorage, error) {
	internalHost := strings.TrimPrefix(strings.TrimPrefix(cfg.MinIOEndpoint, "http://"), "https://")
	internalSecure := strings.HasPrefix(cfg.MinIOEndpoint, "https://")

	internalClient, err := minio.New(internalHost, &minio.Options{
		Creds:  credentials.NewStaticV4(cfg.MinIOAccessKey, cfg.MinIOSecretKey, ""),
		Secure: internalSecure,
	})
	if err != nil {
		return nil, fmt.Errorf("create internal minio client: %w", err)
	}

	pubURL, err := url.Parse(cfg.MinIOPublicEndpoint)
	if err != nil || pubURL.Host == "" {
		return nil, fmt.Errorf("invalid MINIO_PUBLIC_ENDPOINT %q", cfg.MinIOPublicEndpoint)
	}

	// Explicit Region avoids a remote GetBucketLocation call to localhost:9000 from inside the container.
	presignClient, err := minio.New(pubURL.Host, &minio.Options{
		Creds:  credentials.NewStaticV4(cfg.MinIOAccessKey, cfg.MinIOSecretKey, ""),
		Secure: pubURL.Scheme == "https",
		Region: "us-east-1",
	})
	if err != nil {
		return nil, fmt.Errorf("create presign minio client: %w", err)
	}

	scheme := "http"
	if internalSecure {
		scheme = "https"
	}

	return &MinIOStorage{
		internal:       internalClient,
		presign:        presignClient,
		internalBase:   fmt.Sprintf("%s://%s", scheme, internalHost),
		publicEndpoint: strings.TrimRight(cfg.MinIOPublicEndpoint, "/"),
		RawBucket:      cfg.BucketRawVideos,
		HLSBucket:      cfg.BucketHLSStreams,
		ThumbBucket:    cfg.BucketThumbnails,
	}, nil
}

func (s *MinIOStorage) HealthCheck(ctx context.Context) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, s.internalBase+"/minio/health/live", nil)
	if err != nil {
		return err
	}
	client := &http.Client{Timeout: 3 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("minio health returned HTTP %d", resp.StatusCode)
	}
	return nil
}

func (s *MinIOStorage) PresignPut(ctx context.Context, bucket, objectKey string, ttl time.Duration) (string, error) {
	u, err := s.presign.PresignedPutObject(ctx, bucket, objectKey, ttl)
	if err != nil {
		return "", err
	}
	return u.String(), nil
}

func (s *MinIOStorage) PresignGet(ctx context.Context, bucket, objectKey string, ttl time.Duration) (string, error) {
	u, err := s.presign.PresignedGetObject(ctx, bucket, objectKey, ttl, url.Values{})
	if err != nil {
		return "", err
	}
	return u.String(), nil
}

func (s *MinIOStorage) StatObject(ctx context.Context, bucket, objectKey string) (minio.ObjectInfo, error) {
	return s.internal.StatObject(ctx, bucket, objectKey, minio.StatObjectOptions{})
}

func (s *MinIOStorage) ReadObject(ctx context.Context, bucket, objectKey string) ([]byte, error) {
	obj, err := s.internal.GetObject(ctx, bucket, objectKey, minio.GetObjectOptions{})
	if err != nil {
		return nil, err
	}
	defer obj.Close()
	return io.ReadAll(obj)
}

func (s *MinIOStorage) DownloadToFile(ctx context.Context, bucket, objectKey, destPath string) error {
	return s.internal.FGetObject(ctx, bucket, objectKey, destPath, minio.GetObjectOptions{})
}

func (s *MinIOStorage) UploadDirectory(ctx context.Context, bucket, prefix, localDir string) error {
	return filepath.WalkDir(localDir, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if d.IsDir() {
			return nil
		}
		ext := strings.ToLower(filepath.Ext(d.Name()))
		var contentType string
		switch ext {
		case ".m3u8":
			contentType = "application/vnd.apple.mpegurl"
		case ".ts":
			contentType = "video/mp2t"
		default:
			return nil
		}

		rel, err := filepath.Rel(localDir, path)
		if err != nil {
			return err
		}
		objectKey := strings.TrimPrefix(filepath.ToSlash(filepath.Join(prefix, rel)), "/")
		_, err = s.internal.FPutObject(ctx, bucket, objectKey, path, minio.PutObjectOptions{
			ContentType: contentType,
		})
		if err != nil {
			return fmt.Errorf("upload %s: %w", objectKey, err)
		}
		return nil
	})
}

func (s *MinIOStorage) PublicHLSURL(mediaID string) string {
	return fmt.Sprintf("%s/%s/%s/master.m3u8", s.publicEndpoint, s.HLSBucket, mediaID)
}
