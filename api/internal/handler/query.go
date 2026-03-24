package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/bird/know-your-stuff/api/internal/agent"
	"github.com/bird/know-your-stuff/api/internal/config"
	"github.com/bird/know-your-stuff/api/internal/model"
)

// QueryHandler handles user query requests.
type QueryHandler struct {
	Config      *config.Config
	AgentClient *agent.Client
	Logger      *slog.Logger
}

// Handle processes a POST /api/query request.
func (h *QueryHandler) Handle(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, `{"error":"method not allowed"}`, http.StatusMethodNotAllowed)
		return
	}

	var req model.QueryRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, `{"error":"invalid request body"}`, http.StatusBadRequest)
		return
	}

	if req.Question == "" {
		http.Error(w, `{"error":"question is required"}`, http.StatusBadRequest)
		return
	}

	h.Logger.Info("query received", "question_len", len(req.Question))

	agentReq := model.AgentQueryRequest{
		Question:      req.Question,
		Model:         req.Model,
		MaxSteps:      req.MaxSteps,
		KnowledgePath: h.Config.KnowledgeLocalPath,
	}

	resp, err := h.AgentClient.Query(r.Context(), agentReq)
	if err != nil {
		h.Logger.Error("agent query failed", "error", err)
		http.Error(w, `{"error":"failed to process query"}`, http.StatusBadGateway)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(resp)
}
