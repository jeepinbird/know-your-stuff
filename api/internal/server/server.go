package server

import (
	"log/slog"
	"net/http"

	"github.com/jeepinbird/know-your-stuff/api/internal/agent"
	"github.com/jeepinbird/know-your-stuff/api/internal/config"
	"github.com/jeepinbird/know-your-stuff/api/internal/conversation"
	"github.com/jeepinbird/know-your-stuff/api/internal/handler"
	"github.com/jeepinbird/know-your-stuff/api/internal/middleware"
)

// Server holds the application dependencies and builds the HTTP handler.
type Server struct {
	Config      *config.Config
	Logger      *slog.Logger
	AgentClient *agent.Client
	ConvoStore  *conversation.Store
}

// New creates a new Server with all dependencies wired.
func New(cfg *config.Config, logger *slog.Logger) *Server {
	agentClient := agent.NewClient(cfg.AgentURL, cfg.AgentTimeoutSec, logger)
	convoStore := conversation.NewStore(cfg.ConversationTTL, cfg.ConversationMaxTurns)

	return &Server{
		Config:      cfg,
		Logger:      logger,
		AgentClient: agentClient,
		ConvoStore:  convoStore,
	}
}

// Handler returns the fully wired HTTP handler with all routes and middleware.
func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()

	// Health checks (no auth)
	healthH := &handler.HealthHandler{Config: s.Config, AgentClient: s.AgentClient, Logger: s.Logger}
	mux.HandleFunc("GET /healthz", healthH.Liveness)
	mux.HandleFunc("GET /readyz", healthH.Readiness)

	// Query endpoint (requires auth)
	queryH := &handler.QueryHandler{
		Config:      s.Config,
		AgentClient: s.AgentClient,
		Logger:      s.Logger,
		ConvoStore:  s.ConvoStore,
	}
	mux.HandleFunc("POST /api/query", queryH.Handle)

	// Apply middleware stack (innermost first)
	var h http.Handler = mux
	h = middleware.APIKeyAuth(s.Config.APIKeys)(h)
	h = middleware.CORS(s.Config.CORSOrigins)(h)
	h = middleware.Logging(s.Logger)(h)
	h = middleware.Recovery(s.Logger)(h)

	return h
}
