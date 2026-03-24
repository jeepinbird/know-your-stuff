package model

// QueryRequest is the user-facing query payload.
type QueryRequest struct {
	Question string `json:"question"`
	Stream   bool   `json:"stream,omitempty"`
	Model    string `json:"model,omitempty"`
	MaxSteps int    `json:"max_steps,omitempty"`
}

// AgentQueryRequest is sent to the Python agent service.
type AgentQueryRequest struct {
	Question      string `json:"question"`
	Model         string `json:"model,omitempty"`
	MaxSteps      int    `json:"max_steps,omitempty"`
	KnowledgePath string `json:"knowledge_path,omitempty"`
}

// QueryResponse is the user-facing response.
type QueryResponse struct {
	Answer    string         `json:"answer"`
	Sources   []SourceRef    `json:"sources"`
	ToolCalls []ToolCallInfo `json:"tool_calls"`
	Model     string         `json:"model"`
	Duration  int64          `json:"duration_ms"`
	Usage     TokenUsage     `json:"token_usage"`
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
