FROM golang:1.22-alpine AS builder
WORKDIR /src

RUN apk add --no-cache protobuf protobuf-dev \
    && go install google.golang.org/protobuf/cmd/protoc-gen-go@v1.35.2 \
    && go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@v1.5.1

COPY proto ./proto
COPY services/media-worker-service ./services/media-worker-service

WORKDIR /src/services/media-worker-service
RUN protoc -I/src/proto \
        --go_out=. --go_opt=module=github.com/udemy-lms/media-worker-service \
        --go-grpc_out=. --go-grpc_opt=module=github.com/udemy-lms/media-worker-service \
        /src/proto/media_service.proto \
    && go mod tidy \
    && CGO_ENABLED=0 GOOS=linux go build -o /out/media-worker ./cmd/server

FROM alpine:3.19 AS runner
WORKDIR /app

RUN apk add --no-cache ffmpeg ca-certificates wget

COPY --from=builder /out/media-worker /usr/local/bin/media-worker
COPY --from=builder /src/proto ./proto

EXPOSE 8005 8006
CMD ["/usr/local/bin/media-worker"]
