// Package catalog asks catalog-service who may stream a media asset.
package catalog

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"time"
)

var ErrNotFound = errors.New("no lecture uses this media")

type MediaAccess struct {
	// IsPublic is true for free previews of published courses.
	IsPublic      bool     `json:"is_public"`
	InstructorIDs []string `json:"instructor_ids"`
}

func (a MediaAccess) HasInstructor(userID string) bool {
	for _, id := range a.InstructorIDs {
		if strings.EqualFold(id, userID) {
			return true
		}
	}
	return false
}

type Client struct {
	baseURL string
	http    *http.Client
}

func NewClient(baseURL string) *Client {
	return &Client{
		baseURL: strings.TrimRight(baseURL, "/"),
		http:    &http.Client{Timeout: 3 * time.Second},
	}
}

func (c *Client) MediaAccess(ctx context.Context, mediaID string) (MediaAccess, error) {
	endpoint := fmt.Sprintf("%s/api/v1/internal/media/%s/access", c.baseURL, url.PathEscape(mediaID))
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return MediaAccess{}, err
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return MediaAccess{}, err
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusNotFound {
		return MediaAccess{}, ErrNotFound
	}
	if resp.StatusCode != http.StatusOK {
		return MediaAccess{}, fmt.Errorf("catalog-service returned status %d", resp.StatusCode)
	}
	var access MediaAccess
	if err := json.NewDecoder(resp.Body).Decode(&access); err != nil {
		return MediaAccess{}, err
	}
	return access, nil
}
