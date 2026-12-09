package queue

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"sync"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"
)

const (
	EventsExchange     = "udemy.events"
	TranscodeQueueName = "video_transcode_queue"
	MediaTranscodedKey = "media.transcoded"
)

type VideoUploadedEvent struct {
	EventType string `json:"event_type"`
	MediaID   string `json:"media_id"`
	ObjectKey string `json:"object_key"`
}

type MediaTranscodedEvent struct {
	EventType   string `json:"event_type"`
	MediaID     string `json:"media_id"`
	HLSURL      string `json:"hls_url"`
	DurationSec int32  `json:"duration_sec"`
}

type RabbitClient struct {
	url       string
	mu        sync.Mutex
	conn      *amqp.Connection
	pubCh     *amqp.Channel
	connected bool
}

func NewRabbitClient(url string) *RabbitClient {
	return &RabbitClient{url: url}
}

func (r *RabbitClient) Connect() error {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.connectLocked()
}

func (r *RabbitClient) connectLocked() error {
	if r.conn != nil && !r.conn.IsClosed() && r.pubCh != nil && !r.pubCh.IsClosed() {
		r.connected = true
		return nil
	}

	conn, err := amqp.Dial(r.url)
	if err != nil {
		r.connected = false
		return err
	}
	ch, err := conn.Channel()
	if err != nil {
		_ = conn.Close()
		r.connected = false
		return err
	}

	if err := ch.ExchangeDeclare(EventsExchange, "topic", true, false, false, false, nil); err != nil {
		_ = ch.Close()
		_ = conn.Close()
		r.connected = false
		return err
	}
	if _, err := ch.QueueDeclare(TranscodeQueueName, true, false, false, false, nil); err != nil {
		_ = ch.Close()
		_ = conn.Close()
		r.connected = false
		return err
	}

	r.conn = conn
	r.pubCh = ch
	r.connected = true
	return nil
}

func (r *RabbitClient) IsConnected() bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.connected && r.conn != nil && !r.conn.IsClosed()
}

func (r *RabbitClient) PublishVideoUploaded(ctx context.Context, mediaID, objectKey string) error {
	payload, err := json.Marshal(VideoUploadedEvent{
		EventType: "VideoUploadedEvent",
		MediaID:   mediaID,
		ObjectKey: objectKey,
	})
	if err != nil {
		return err
	}

	r.mu.Lock()
	defer r.mu.Unlock()
	if err := r.connectLocked(); err != nil {
		return fmt.Errorf("rabbitmq connect: %w", err)
	}

	return r.pubCh.PublishWithContext(ctx, "", TranscodeQueueName, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		Body:         payload,
	})
}

func (r *RabbitClient) PublishMediaTranscoded(ctx context.Context, mediaID, hlsURL string, durationSec int32) error {
	payload, err := json.Marshal(MediaTranscodedEvent{
		EventType:   "MediaTranscoded",
		MediaID:     mediaID,
		HLSURL:      hlsURL,
		DurationSec: durationSec,
	})
	if err != nil {
		return err
	}

	r.mu.Lock()
	defer r.mu.Unlock()
	if err := r.connectLocked(); err != nil {
		return fmt.Errorf("rabbitmq connect: %w", err)
	}

	return r.pubCh.PublishWithContext(ctx, EventsExchange, MediaTranscodedKey, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		Body:         payload,
	})
}

func (r *RabbitClient) ConsumeTranscodeQueue(ctx context.Context, handler func(context.Context, VideoUploadedEvent) error) {
	for {
		if ctx.Err() != nil {
			return
		}

		if err := r.consumeOnce(ctx, handler); err != nil && ctx.Err() == nil {
			log.Printf("[media-worker-service] transcode consumer disconnected: %v (retrying in 3s)", err)
			select {
			case <-ctx.Done():
				return
			case <-time.After(3 * time.Second):
			}
		}
	}
}

func (r *RabbitClient) consumeOnce(ctx context.Context, handler func(context.Context, VideoUploadedEvent) error) error {
	conn, err := amqp.Dial(r.url)
	if err != nil {
		return err
	}
	defer conn.Close()

	ch, err := conn.Channel()
	if err != nil {
		return err
	}
	defer ch.Close()

	if _, err := ch.QueueDeclare(TranscodeQueueName, true, false, false, false, nil); err != nil {
		return err
	}
	if err := ch.Qos(1, 0, false); err != nil {
		return err
	}

	msgs, err := ch.Consume(TranscodeQueueName, "", false, false, false, false, nil)
	if err != nil {
		return err
	}

	log.Printf("[media-worker-service] worker consuming queue '%s'", TranscodeQueueName)

	for {
		select {
		case <-ctx.Done():
			return nil
		case msg, ok := <-msgs:
			if !ok {
				return fmt.Errorf("delivery channel closed")
			}

			var evt VideoUploadedEvent
			if err := json.Unmarshal(msg.Body, &evt); err != nil {
				log.Printf("[media-worker-service] invalid VideoUploadedEvent payload: %v", err)
				_ = msg.Nack(false, false)
				continue
			}

			if err := handler(ctx, evt); err != nil {
				log.Printf("[media-worker-service] transcode job failed for media_id=%s: %v", evt.MediaID, err)
				_ = msg.Nack(false, false)
				continue
			}
			_ = msg.Ack(false)
		}
	}
}

func (r *RabbitClient) Close() error {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.connected = false
	if r.pubCh != nil && !r.pubCh.IsClosed() {
		_ = r.pubCh.Close()
	}
	if r.conn != nil && !r.conn.IsClosed() {
		return r.conn.Close()
	}
	return nil
}
