package main

import (
	"context"
	"errors"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	mediav1 "github.com/udemy-lms/media-worker-service/gen/media/v1"
	"github.com/udemy-lms/media-worker-service/internal/config"
	"github.com/udemy-lms/media-worker-service/internal/grpcapi"
	"github.com/udemy-lms/media-worker-service/internal/hls"
	"github.com/udemy-lms/media-worker-service/internal/httpapi"
	"github.com/udemy-lms/media-worker-service/internal/queue"
	"github.com/udemy-lms/media-worker-service/internal/storage"
	"github.com/udemy-lms/media-worker-service/internal/store"
	"github.com/udemy-lms/media-worker-service/internal/worker"
	"google.golang.org/grpc"
	"google.golang.org/grpc/health"
	"google.golang.org/grpc/health/grpc_health_v1"
	"google.golang.org/grpc/reflection"
)

const serviceName = "media-worker-service"

func main() {
	cfg := config.Load()

	minioStorage, err := storage.NewMinIOStorage(cfg)
	if err != nil {
		log.Fatalf("[%s] failed to initialize MinIO storage: %v", serviceName, err)
	}

	redisStore := store.NewRedisStore(cfg.RedisAddr, cfg.RedisPassword)
	defer redisStore.Close()

	rabbitClient := queue.NewRabbitClient(cfg.RabbitMQURL)
	if err := rabbitClient.Connect(); err != nil {
		log.Printf("[%s] initial RabbitMQ connection deferred: %v", serviceName, err)
	}
	defer rabbitClient.Close()

	workerCtx, workerCancel := context.WithCancel(context.Background())
	defer workerCancel()

	transcoder := worker.NewTranscoder(minioStorage, rabbitClient, redisStore)
	transcoder.Start(workerCtx)

	hlsSigner := hls.NewSigner(cfg.JWTAccessSecret, cfg.PublicAPIURL)

	grpcLis, err := net.Listen("tcp", ":"+cfg.GRPCPort)
	if err != nil {
		log.Fatalf("[%s] failed to listen on gRPC port %s: %v", serviceName, cfg.GRPCPort, err)
	}

	grpcServer := grpc.NewServer(grpc.UnaryInterceptor(grpcapi.RequireServiceToken(cfg.JWTAccessSecret)))
	mediav1.RegisterMediaServiceServer(grpcServer, grpcapi.NewMediaServer(minioStorage, redisStore, hlsSigner))

	healthServer := health.NewServer()
	healthServer.SetServingStatus("", grpc_health_v1.HealthCheckResponse_SERVING)
	healthServer.SetServingStatus("elearning.media.v1.MediaService", grpc_health_v1.HealthCheckResponse_SERVING)
	grpc_health_v1.RegisterHealthServer(grpcServer, healthServer)
	reflection.Register(grpcServer)

	httpHandler := httpapi.NewServer(cfg, minioStorage, rabbitClient, redisStore, hlsSigner).Handler()
	httpServer := &http.Server{
		Addr:              ":" + cfg.HTTPPort,
		Handler:           httpHandler,
		ReadHeaderTimeout: 10 * time.Second,
	}

	errCh := make(chan error, 2)

	go func() {
		log.Printf("[%s] gRPC server listening on :%s", serviceName, cfg.GRPCPort)
		if err := grpcServer.Serve(grpcLis); err != nil {
			errCh <- fmt.Errorf("gRPC serve error: %w", err)
		}
	}()

	go func() {
		log.Printf("[%s] HTTP server listening on :%s", serviceName, cfg.HTTPPort)
		if err := httpServer.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- fmt.Errorf("HTTP serve error: %w", err)
		}
	}()

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGTERM, syscall.SIGINT)

	select {
	case sig := <-sigCh:
		log.Printf("[%s] received signal %s, shutting down...", serviceName, sig)
	case serveErr := <-errCh:
		log.Fatalf("[%s] fatal server error: %v", serviceName, serveErr)
	}

	workerCancel()
	healthServer.Shutdown()
	grpcServer.GracefulStop()

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := httpServer.Shutdown(shutdownCtx); err != nil {
		log.Printf("[%s] HTTP shutdown error: %v", serviceName, err)
	}
}
