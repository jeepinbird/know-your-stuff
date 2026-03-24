package config

import (
	"log/slog"
	"os"
	"strconv"
	"strings"
	"time"
)

// Config holds all service configuration, loaded from environment variables.
type Config struct {
	ListenAddr string
	LogLevel   slog.Level

	// Agent communication
	AgentURL       string
	AgentTimeoutSec int

	// Authentication
	APIKeys []string

	// Rate limiting
	RateLimitRPS   float64
	RateLimitBurst int

	// Knowledge repo
	KnowledgeRepoURL    string
	KnowledgeRepoBranch string
	KnowledgeLocalPath  string
	KnowledgeGitToken   string

	// Sync
	SyncMode         string
	SyncPollInterval time.Duration

	// Kafka
	KafkaBrokers []string
	KafkaTopic   string
	KafkaGroupID string

	// Webhook
	WebhookSecret string

	// CORS
	CORSOrigins []string

	// Conversations
	ConversationTTL      time.Duration
	ConversationMaxTurns int
}

// Load reads configuration from environment variables with sensible defaults.
func Load() *Config {
	return &Config{
		ListenAddr:  envOr("KYS_LISTEN_ADDR", ":8080"),
		LogLevel:    parseLogLevel(envOr("KYS_LOG_LEVEL", "info")),

		AgentURL:       envOr("KYS_AGENT_URL", "http://localhost:8000"),
		AgentTimeoutSec: envInt("KYS_AGENT_TIMEOUT_SEC", 120),

		APIKeys: envList("KYS_API_KEYS"),

		RateLimitRPS:   envFloat("KYS_RATE_LIMIT_RPS", 10),
		RateLimitBurst: envInt("KYS_RATE_LIMIT_BURST", 20),

		KnowledgeRepoURL:    envOr("KYS_KNOWLEDGE_REPO_URL", ""),
		KnowledgeRepoBranch: envOr("KYS_KNOWLEDGE_REPO_BRANCH", "main"),
		KnowledgeLocalPath:  envOr("KYS_KNOWLEDGE_LOCAL_PATH", "/data/knowledge"),
		KnowledgeGitToken:   envOr("KYS_KNOWLEDGE_GIT_TOKEN", ""),

		SyncMode:         envOr("KYS_SYNC_MODE", "poll"),
		SyncPollInterval: envDuration("KYS_SYNC_POLL_INTERVAL", 5*time.Minute),

		KafkaBrokers: envList("KYS_KAFKA_BROKERS"),
		KafkaTopic:   envOr("KYS_KAFKA_TOPIC", "knowledge-sync"),
		KafkaGroupID: envOr("KYS_KAFKA_GROUP_ID", "kys-sync"),

		WebhookSecret: envOr("KYS_WEBHOOK_SECRET", ""),

		CORSOrigins: envListOr("KYS_CORS_ORIGINS", []string{"*"}),

		ConversationTTL:      envDuration("KYS_CONVERSATION_TTL", 30*time.Minute),
		ConversationMaxTurns: envInt("KYS_CONVERSATION_MAX_TURNS", 10),
	}
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func envInt(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return fallback
}

func envFloat(key string, fallback float64) float64 {
	if v := os.Getenv(key); v != "" {
		if f, err := strconv.ParseFloat(v, 64); err == nil {
			return f
		}
	}
	return fallback
}

func envDuration(key string, fallback time.Duration) time.Duration {
	if v := os.Getenv(key); v != "" {
		if d, err := time.ParseDuration(v); err == nil {
			return d
		}
	}
	return fallback
}

func envList(key string) []string {
	if v := os.Getenv(key); v != "" {
		return strings.Split(v, ",")
	}
	return nil
}

func envListOr(key string, fallback []string) []string {
	if v := os.Getenv(key); v != "" {
		return strings.Split(v, ",")
	}
	return fallback
}

func parseLogLevel(s string) slog.Level {
	switch strings.ToLower(s) {
	case "debug":
		return slog.LevelDebug
	case "warn", "warning":
		return slog.LevelWarn
	case "error":
		return slog.LevelError
	default:
		return slog.LevelInfo
	}
}
