package hls

import (
	"net/url"
	"strings"
	"testing"
	"time"
)

const mediaID = "6639789e-5c01-465b-b7f0-3b266a217405"

func TestSignatureLifecycle(t *testing.T) {
	now := time.Unix(1_800_000_000, 0)
	s := NewSigner("secret", "http://localhost:8000/api/v1/")
	u, err := url.Parse(s.PlaylistURL(mediaID, MasterPlaylist, now.Add(time.Hour)))
	if err != nil {
		t.Fatal(err)
	}
	if want := "/api/v1/media/" + mediaID + "/hls/master.m3u8"; u.Path != want {
		t.Fatalf("path = %s, want %s", u.Path, want)
	}
	exp, sig := u.Query().Get("expires"), u.Query().Get("signature")

	if _, ok := s.Verify(mediaID, exp, sig, now); !ok {
		t.Error("valid signature rejected")
	}
	if _, ok := s.Verify("another-media", exp, sig, now); ok {
		t.Error("signature accepted for a different media ID")
	}
	if _, ok := s.Verify(mediaID, "1900000000", sig, now); ok {
		t.Error("signature accepted with an altered expiry")
	}
	if _, ok := s.Verify(mediaID, exp, sig, now.Add(time.Hour)); ok {
		t.Error("expired signature accepted")
	}
	if _, ok := s.Verify(mediaID, "", "", now); ok {
		t.Error("missing signature accepted")
	}
}

func TestRewrite(t *testing.T) {
	s := NewSigner("secret", "http://api")
	exp := time.Unix(1_800_000_000, 0)
	sign := func(rel string) (string, error) { return "http://minio/" + rel + "?sig", nil }

	master, err := s.Rewrite("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\n720p/index.m3u8\n", mediaID, MasterPlaylist, exp, sign)
	if err != nil {
		t.Fatal(err)
	}
	want := "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\n" + s.PlaylistURL(mediaID, "720p/index.m3u8", exp) + "\n"
	if master != want {
		t.Errorf("master = %q, want %q", master, want)
	}

	variant, err := s.Rewrite("#EXTINF:4.0,\nseg_000.ts\n", mediaID, "720p/index.m3u8", exp, sign)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(variant, "\nhttp://minio/720p/seg_000.ts?sig\n") {
		t.Errorf("segment not signed: %q", variant)
	}

	if _, err := s.Rewrite("../../other/seg.ts\n", mediaID, "720p/index.m3u8", exp, sign); err == nil {
		t.Error("URI escaping the media root was accepted")
	}
}

func TestValidPlaylistPath(t *testing.T) {
	for p, want := range map[string]bool{
		"master.m3u8": true, "720p/index.m3u8": true,
		"../x/master.m3u8": false, "720p/../../x.m3u8": false, "/master.m3u8": false,
		"720p/seg_000.ts": false, "": false,
	} {
		if got := ValidPlaylistPath(p); got != want {
			t.Errorf("ValidPlaylistPath(%q) = %v, want %v", p, got, want)
		}
	}
}
