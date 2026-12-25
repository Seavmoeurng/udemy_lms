package grpcapi

import (
	"context"
	"strings"

	mediav1 "github.com/udemy-lms/media-worker-service/gen/media/v1"
	"github.com/udemy-lms/media-worker-service/internal/auth"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/metadata"
	"google.golang.org/grpc/status"
)

// RequireServiceToken restricts MediaService calls to other backend services, which must
// send "authorization: Bearer <service token>". Health checks and reflection stay open.
func RequireServiceToken(secret string) grpc.UnaryServerInterceptor {
	prefix := "/" + mediav1.MediaService_ServiceDesc.ServiceName + "/"
	return func(ctx context.Context, req any, info *grpc.UnaryServerInfo, handler grpc.UnaryHandler) (any, error) {
		if strings.HasPrefix(info.FullMethod, prefix) {
			md, _ := metadata.FromIncomingContext(ctx)
			values := md.Get("authorization")
			if len(values) != 1 || !auth.IsServiceToken(values[0], secret) {
				return nil, status.Error(codes.Unauthenticated, "a valid service token is required")
			}
		}
		return handler(ctx, req)
	}
}
