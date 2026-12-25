// Package hls issues signed playlist URLs and rewrites HLS playlists so that every
// child playlist and segment they reference is individually signed.
//
// The HLS bucket is private, and relative URIs inside a playlist do not inherit the
// query-string signature of their parent, so signing master.m3u8 alone is not enough.
package hls

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/url"
	"path"
	"strconv"
	"strings"
	"time"
)

const (
	// StreamTTL must outlast a viewing session: segment URLs are fixed when a playlist loads.
	StreamTTL      = 6 * time.Hour
	MasterPlaylist = "master.m3u8"
)

type Signer struct {
	secret  []byte
	baseURL string
}

// NewSigner takes the browser-facing API base URL, e.g. http://localhost:8000/api/v1.
func NewSigner(secret, publicAPIURL string) *Signer {
	return &Signer{secret: []byte(secret), baseURL: strings.TrimRight(publicAPIURL, "/")}
}

// PlaylistURL returns a signed URL for a playlist path relative to the media's HLS root.
func (s *Signer) PlaylistURL(mediaID, playlist string, expires time.Time) string {
	exp := strconv.FormatInt(expires.Unix(), 10)
	query := url.Values{"expires": {exp}, "signature": {s.sign(mediaID, exp)}}
	return fmt.Sprintf("%s/media/%s/hls/%s?%s", s.baseURL, mediaID, playlist, query.Encode())
}

// Verify checks a playlist URL's signature and returns its expiry.
func (s *Signer) Verify(mediaID, expires, signature string, now time.Time) (time.Time, bool) {
	if !hmac.Equal([]byte(s.sign(mediaID, expires)), []byte(signature)) {
		return time.Time{}, false
	}
	unix, err := strconv.ParseInt(expires, 10, 64)
	if err != nil || now.Unix() >= unix {
		return time.Time{}, false
	}
	return time.Unix(unix, 0), true
}

// sign covers every playlist of one media asset until the given expiry.
func (s *Signer) sign(mediaID, expires string) string {
	mac := hmac.New(sha256.New, s.secret)
	mac.Write([]byte("hls-playlist\n" + mediaID + "\n" + expires))
	return hex.EncodeToString(mac.Sum(nil))
}

// ValidPlaylistPath accepts only clean, relative .m3u8 paths.
func ValidPlaylistPath(p string) bool {
	return strings.HasSuffix(p, ".m3u8") && !strings.HasPrefix(p, "/") &&
		!strings.HasPrefix(p, "..") && path.Clean(p) == p
}

// Rewrite replaces each relative URI line in a playlist with a signed URL. Child
// playlists go back through this service; segments are signed by signSegment, which
// receives the path relative to the media's HLS root.
func (s *Signer) Rewrite(
	body, mediaID, playlist string,
	expires time.Time,
	signSegment func(relPath string) (string, error),
) (string, error) {
	lines := strings.Split(body, "\n")
	for i, line := range lines {
		uri := strings.TrimSpace(line)
		if uri == "" || strings.HasPrefix(uri, "#") {
			continue
		}
		rel := path.Join(path.Dir(playlist), uri)
		if strings.HasPrefix(rel, "..") || strings.Contains(uri, "://") {
			return "", fmt.Errorf("playlist %s references unsupported URI %q", playlist, uri)
		}
		if strings.HasSuffix(rel, ".m3u8") {
			lines[i] = s.PlaylistURL(mediaID, rel, expires)
			continue
		}
		signed, err := signSegment(rel)
		if err != nil {
			return "", fmt.Errorf("sign segment %s: %w", rel, err)
		}
		lines[i] = signed
	}
	return strings.Join(lines, "\n"), nil
}
