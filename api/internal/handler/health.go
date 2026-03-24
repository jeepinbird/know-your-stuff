package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"
	"os"

	"github.com/jeepinbird/know-your-stuff/api/internal/agent"
	"github.com/jeepinbird/know-your-stuff/api/internal/config"
)

// HealthHandler provides liveness and readiness checks.
type HealthHandler struct {
	Config      *config.Config
	AgentClient *agent.Client
	Logger      *slog.Logger
}

// Liveness is a simple alive check — always returns 200 if the process is running.
func (h *HealthHandler) Liveness(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(map[string]string{"status": "ok"}); err != nil {
		h.Logger.Error("failed to write liveness response", "error", err)
	}
}

// Readiness checks that the agent is reachable and the knowledge directory exists.
func (h *HealthHandler) Readiness(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")

	// Check knowledge directory exists
	if _, err := os.Stat(h.Config.KnowledgeLocalPath); os.IsNotExist(err) {
		w.WriteHeader(http.StatusServiceUnavailable)
		if err := json.NewEncoder(w).Encode(map[string]string{
			"status": "not ready",
			"reason": "knowledge directory not found",
		}); err != nil {
			h.Logger.Error("failed to write readiness response", "error", err)
		}
		return
	}

	// Check agent is healthy
	if err := h.AgentClient.Health(r.Context()); err != nil {
		w.WriteHeader(http.StatusServiceUnavailable)
		if err := json.NewEncoder(w).Encode(map[string]string{
			"status": "not ready",
			"reason": "agent service unreachable",
		}); err != nil {
			h.Logger.Error("failed to write readiness response", "error", err)
		}
		return
	}

	if err := json.NewEncoder(w).Encode(map[string]string{"status": "ready"}); err != nil {
		h.Logger.Error("failed to write readiness response", "error", err)
	}
}
