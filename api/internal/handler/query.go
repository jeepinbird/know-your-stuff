package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/jeepinbird/know-your-stuff/api/internal/agent"
	"github.com/jeepinbird/know-your-stuff/api/internal/config"
	"github.com/jeepinbird/know-your-stuff/api/internal/conversation"
	"github.com/jeepinbird/know-your-stuff/api/internal/model"
)

// QueryHandler handles user query requests.
type QueryHandler struct {
	Config      *config.Config
	AgentClient *agent.Client
	Logger      *slog.Logger
	ConvoStore  *conversation.Store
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

	// Load or create conversation
	var conversationID string
	var priorTurns []model.PriorTurn

	if req.ConversationID != "" {
		convo, ok := h.ConvoStore.Get(req.ConversationID)
		if !ok {
			http.Error(w, `{"error":"conversation not found or expired"}`, http.StatusNotFound)
			return
		}
		conversationID = convo.ID
		priorTurns = turnsToModel(convo.Turns)
	} else {
		convo := h.ConvoStore.Create()
		conversationID = convo.ID
	}

	h.Logger.Info("query received",
		"question_len", len(req.Question),
		"conversation_id", conversationID,
		"prior_turns", len(priorTurns),
	)

	agentReq := model.AgentQueryRequest{
		Question:      req.Question,
		Model:         req.Model,
		MaxSteps:      req.MaxSteps,
		KnowledgePath: h.Config.KnowledgeLocalPath,
		PriorTurns:    priorTurns,
	}

	resp, err := h.AgentClient.Query(r.Context(), agentReq)
	if err != nil {
		h.Logger.Error("agent query failed", "error", err)
		http.Error(w, `{"error":"failed to process query"}`, http.StatusBadGateway)
		return
	}

	// Save this turn to the conversation
	sourcePaths := make([]string, len(resp.Sources))
	for i, s := range resp.Sources {
		sourcePaths[i] = s.Path
	}
	if !h.ConvoStore.AddTurn(conversationID, conversation.Turn{
		Question: req.Question,
		Answer:   resp.Answer,
		Sources:  sourcePaths,
	}) {
		h.Logger.Warn("conversation expired before turn could be saved",
			"conversation_id", conversationID,
		)
	}

	resp.ConversationID = conversationID

	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(resp); err != nil {
		h.Logger.Error("failed to write query response", "error", err)
	}
}

// turnsToModel converts internal conversation turns to the API model format.
func turnsToModel(turns []conversation.Turn) []model.PriorTurn {
	if len(turns) == 0 {
		return nil
	}
	out := make([]model.PriorTurn, len(turns))
	for i, t := range turns {
		sources := make([]model.SourceRef, len(t.Sources))
		for j, path := range t.Sources {
			sources[j] = model.SourceRef{Path: path}
		}
		out[i] = model.PriorTurn{
			Question: t.Question,
			Answer:   t.Answer,
			Sources:  sources,
		}
	}
	return out
}
