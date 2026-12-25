package httpapi

import (
	"context"
	"errors"
	"path"
	"strings"

	"github.com/google/uuid"
	"github.com/udemy-lms/media-worker-service/internal/auth"
	"github.com/udemy-lms/media-worker-service/internal/catalog"
)

type ownerStore interface {
	SetOwner(ctx context.Context, mediaID, userID string) error
	GetOwner(ctx context.Context, mediaID string) (string, error)
}

// ownsMedia reports whether the user may replace a video. The uploader is recorded when
// the upload URL is issued; media without a record belongs to the lecture's instructor.
func (s *Server) ownsMedia(ctx context.Context, claims auth.Claims, mediaID string) (bool, error) {
	if claims.Role == "ADMIN" {
		return true, nil
	}
	owner, err := s.owners.GetOwner(ctx, mediaID)
	if err != nil {
		return false, err
	}
	if owner != "" {
		return strings.EqualFold(owner, claims.UserID), nil
	}
	access, err := s.catalog.MediaAccess(ctx, mediaID)
	if errors.Is(err, catalog.ErrNotFound) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	return access.HasInstructor(claims.UserID), nil
}

// canPublishUpload checks the target video and, when it differs, the raw upload used as
// its source: otherwise anyone could publish a copy of someone else's upload.
func (s *Server) canPublishUpload(ctx context.Context, claims auth.Claims, mediaID, objectKey string) (bool, error) {
	ok, err := s.ownsMedia(ctx, claims, mediaID)
	if err != nil || !ok {
		return false, err
	}
	sourceID := strings.TrimSuffix(objectKey, path.Ext(objectKey))
	if sourceID == mediaID {
		return true, nil
	}
	if _, err := uuid.Parse(sourceID); err != nil {
		return false, nil
	}
	return s.ownsMedia(ctx, claims, sourceID)
}
