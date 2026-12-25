package httpapi

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/udemy-lms/media-worker-service/internal/catalog"
	"github.com/udemy-lms/media-worker-service/internal/config"
)

const testSecret = "test-secret"

func bearer(t *testing.T, secret, tokenType, sub, role string) string {
	t.Helper()
	token, err := jwt.NewWithClaims(jwt.SigningMethodHS256, jwt.MapClaims{
		"sub": sub, "type": tokenType, "role": role, "exp": time.Now().Add(time.Minute).Unix(),
	}).SignedString([]byte(secret))
	if err != nil {
		t.Fatal(err)
	}
	return "Bearer " + token
}

func TestAuthorizeStream(t *testing.T) {
	const (
		paid    = `{"is_public":false,"instructor_ids":["owner"]}`
		preview = `{"is_public":true,"instructor_ids":["owner"]}`
	)
	cases := []struct {
		name          string
		catalogStatus int
		catalogBody   string
		auth          string
		want          int
	}{
		{"visitor, paid", 200, paid, "", 401},
		{"visitor, free preview", 200, preview, "", 200},
		{"expired or bad token, free preview", 200, preview, "Bearer junk", 200},
		{"student, paid", 200, paid, bearer(t, testSecret, "access", "someone", "STUDENT"), 403},
		{"other instructor", 200, paid, bearer(t, testSecret, "access", "other", "INSTRUCTOR"), 403},
		{"owning instructor", 200, paid, bearer(t, testSecret, "access", "owner", "INSTRUCTOR"), 200},
		{"admin", 200, paid, bearer(t, testSecret, "access", "boss", "ADMIN"), 200},
		{"service token is for gRPC only", 200, paid, bearer(t, testSecret, "service", "learning", ""), 401},
		{"forged token", 200, paid, bearer(t, "wrong", "access", "owner", "INSTRUCTOR"), 401},
		{"refresh token", 200, paid, bearer(t, testSecret, "refresh", "owner", "INSTRUCTOR"), 401},
		{"unknown media", 404, `{}`, bearer(t, testSecret, "access", "owner", "INSTRUCTOR"), 403},
		{"catalog down fails closed", 500, `{}`, "", 503},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(tc.catalogStatus)
				_, _ = w.Write([]byte(tc.catalogBody))
			}))
			defer upstream.Close()

			s := &Server{cfg: config.Config{JWTAccessSecret: testSecret}, catalog: catalog.NewClient(upstream.URL)}
			req := httptest.NewRequest(http.MethodGet, "/api/v1/media/m/stream-url", nil)
			if tc.auth != "" {
				req.Header.Set("Authorization", tc.auth)
			}
			rec := httptest.NewRecorder()
			allowed := s.authorizeStream(rec, req, "m")
			if allowed != (tc.want == 200) || rec.Code != tc.want {
				t.Fatalf("allowed=%v status=%d, want status %d", allowed, rec.Code, tc.want)
			}
		})
	}
}
