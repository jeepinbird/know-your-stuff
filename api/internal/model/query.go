package model

// QueryRequest is the user-facing query payload.
type QueryRequest struct {
	Question       string `json:"question"`
	ConversationID string `json:"conversation_id,omitempty"`
	Stream         bool   `json:"stream,omitempty"`
	Model          string `json:"model,omitempty"`
	MaxSteps       int    `json:"max_steps,omitempty"`
}

// PriorTurn is a condensed record of a previous Q&A exchange,
// sent to the agent so it can maintain conversation context.
type PriorTurn struct {
	Question string      `json:"question"`
	Answer   string      `json:"answer"`
	Sources  []SourceRef `json:"sources,omitempty"`
}

// AgentQueryRequest is sent to the Python agent service.
type AgentQueryRequest struct {
	Question      string      `json:"question"`
	Model         string      `json:"model,omitempty"`
	MaxSteps      int         `json:"max_steps,omitempty"`
	KnowledgePath string      `json:"knowledge_path,omitempty"`
	PriorTurns    []PriorTurn `json:"prior_turns,omitempty"`
}

// QueryResponse is the user-facing response.
type QueryResponse struct {
	ConversationID string         `json:"conversation_id,omitempty"`
	Answer         string         `json:"answer"`
	Sources        []SourceRef    `json:"sources"`
	ToolCalls      []ToolCallInfo `json:"tool_calls"`
	Model          string         `json:"model"`
	Duration       int64          `json:"duration_ms"`
	Usage          TokenUsage     `json:"token_usage"`
}

type SourceRef struct {
	Path    string `json:"path"`
	Lines   string `json:"lines,omitempty"`
	Snippet string `json:"snippet,omitempty"`
}

type ToolCallInfo struct {
	Tool       string `json:"tool"`
	Input      string `json:"input"`
	Output     string `json:"output"`
	DurationMs int64  `json:"duration_ms"`
}

type TokenUsage struct {
	InputTokens  int `json:"input_tokens"`
	OutputTokens int `json:"output_tokens"`
	TotalTokens  int `json:"total_tokens"`
}
