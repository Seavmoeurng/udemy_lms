package grpcapi

import (
	"context"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
	mediav1 "github.com/udemy-lms/media-worker-service/gen/media/v1"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/metadata"
	"google.golang.org/grpc/status"
)

func TestRequireServiceToken(t *testing.T) {
	token := func(tokenType string) string {
		signed, err := jwt.NewWithClaims(jwt.SigningMethodHS256, jwt.MapClaims{
			"sub": "x", "type": tokenType, "exp": time.Now().Add(time.Minute).Unix(),
		}).SignedString([]byte("secret"))
		if err != nil {
			t.Fatal(err)
		}
		return "Bearer " + signed
	}
	streamURL := mediav1.MediaService_GetSignedStreamUrl_FullMethodName
	cases := []struct {
		name, method, auth string
		want               codes.Code
	}{
		{"no token", streamURL, "", codes.Unauthenticated},
		{"user token", streamURL, token("access"), codes.Unauthenticated},
		{"service token", streamURL, token("service"), codes.OK},
		{"health check", "/grpc.health.v1.Health/Check", "", codes.OK},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			ctx := context.Background()
			if tc.auth != "" {
				ctx = metadata.NewIncomingContext(ctx, metadata.Pairs("authorization", tc.auth))
			}
			_, err := RequireServiceToken("secret")(ctx, nil, &grpc.UnaryServerInfo{FullMethod: tc.method},
				func(context.Context, any) (any, error) { return nil, nil })
			if status.Code(err) != tc.want {
				t.Fatalf("got %v, want %v", status.Code(err), tc.want)
			}
		})
	}
}
