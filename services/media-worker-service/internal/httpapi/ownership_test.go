package httpapi

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/udemy-lms/media-worker-service/internal/auth"
	"github.com/udemy-lms/media-worker-service/internal/catalog"
)

type fakeOwners struct {
	owners map[string]string
	err    error
}

func (f fakeOwners) SetOwner(context.Context, string, string) error { return f.err }
func (f fakeOwners) GetOwner(_ context.Context, id string) (string, error) {
	return f.owners[id], f.err
}

func TestCanPublishUpload(t *testing.T) {
	const (
		mine     = "11111111-1111-1111-1111-111111111111" // uploaded by alice
		theirs   = "22222222-2222-2222-2222-222222222222" // uploaded by bob
		seeded   = "33333333-3333-3333-3333-333333333333" // no uploader; alice's lecture
		orphaned = "44444444-4444-4444-4444-444444444444" // unknown everywhere
	)
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !strings.Contains(r.URL.Path, seeded) {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		_, _ = w.Write([]byte(`{"instructor_ids":["alice"]}`))
	}))
	defer upstream.Close()
	owners := map[string]string{mine: "alice", theirs: "bob"}

	cases := []struct {
		name, role, media, key string
		want                   bool
	}{
		{"own upload", "INSTRUCTOR", mine, mine + ".mp4", true},
		{"overwrite another's video", "INSTRUCTOR", theirs, mine + ".mp4", false},
		{"publish another's raw upload", "INSTRUCTOR", mine, theirs + ".mp4", false},
		{"own upload onto own seeded lecture", "INSTRUCTOR", seeded, mine + ".mp4", true},
		{"unknown video", "INSTRUCTOR", orphaned, orphaned + ".mp4", false},
		{"key is not an upload", "INSTRUCTOR", mine, "../secret.mp4", false},
		{"admin", "ADMIN", theirs, theirs + ".mp4", true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			s := &Server{catalog: catalog.NewClient(upstream.URL), owners: fakeOwners{owners: owners}}
			got, err := s.canPublishUpload(context.Background(), auth.Claims{UserID: "alice", Role: tc.role}, tc.media, tc.key)
			if err != nil || got != tc.want {
				t.Fatalf("got %v, %v; want %v", got, err, tc.want)
			}
		})
	}

	s := &Server{catalog: catalog.NewClient(upstream.URL), owners: fakeOwners{err: errors.New("redis down")}}
	if ok, err := s.canPublishUpload(context.Background(), auth.Claims{UserID: "alice", Role: "INSTRUCTOR"}, mine, mine+".mp4"); ok || err == nil {
		t.Fatal("must fail closed when ownership cannot be read")
	}
}
