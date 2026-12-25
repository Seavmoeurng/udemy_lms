package config

import (
	"os"
	"strings"
)

type Config struct {
	GRPCPort            string
	HTTPPort            string
	RedisAddr           string
	RedisPassword       string
	RabbitMQURL         string
	MinIOEndpoint       string
	MinIOPublicEndpoint string
	PublicAPIURL        string
	CatalogServiceURL   string
	MinIOAccessKey      string
	MinIOSecretKey      string
	BucketRawVideos     string
	BucketHLSStreams    string
	BucketThumbnails    string
	JWTAccessSecret     string
}

func envOrDefault(key, fallback string) string {
	if val := strings.TrimSpace(os.Getenv(key)); val != "" {
		return val
	}
	return fallback
}

func Load() Config {
	return Config{
		GRPCPort:            envOrDefault("GRPC_PORT", "8005"),
		HTTPPort:            envOrDefault("HTTP_PORT", "8006"),
		RedisAddr:           envOrDefault("REDIS_ADDR", "redis:6379"),
		RedisPassword:       os.Getenv("REDIS_PASSWORD"),
		RabbitMQURL:         envOrDefault("RABBITMQ_URL", "amqp://udemy_mq:udemy_mq_pass@rabbitmq:5672/"),
		MinIOEndpoint:       envOrDefault("MINIO_ENDPOINT", "minio:9000"),
		MinIOPublicEndpoint: envOrDefault("MINIO_PUBLIC_ENDPOINT", "http://localhost:9000"),
		PublicAPIURL:        envOrDefault("PUBLIC_API_URL", "http://localhost:8000/api/v1"),
		CatalogServiceURL:   envOrDefault("CATALOG_SERVICE_URL", "http://catalog-service:8002"),
		MinIOAccessKey:      envOrDefault("MINIO_ACCESS_KEY", "minioadmin"),
		MinIOSecretKey:      envOrDefault("MINIO_SECRET_KEY", "minioadmin123"),
		BucketRawVideos:     envOrDefault("MINIO_BUCKET_RAW_VIDEOS", "raw-videos"),
		BucketHLSStreams:    envOrDefault("MINIO_BUCKET_HLS_STREAMS", "hls-streams"),
		BucketThumbnails:    envOrDefault("MINIO_BUCKET_THUMBNAILS", "thumbnails"),
		JWTAccessSecret:     envOrDefault("JWT_ACCESS_SECRET", "dev_jwt_access_secret_change_in_prod_32chars"),
	}
}

