package conversation

import (
	"crypto/rand"
	"fmt"
	"sync"
	"time"
)

// Turn holds a single question/answer exchange.
type Turn struct {
	Question string
	Answer   string
	Sources  []string // file paths
}

// Conversation holds the state of a multi-turn session.
type Conversation struct {
	ID           string
	Turns        []Turn
	CreatedAt    time.Time
	LastAccessAt time.Time
}

// Store is a thread-safe in-memory conversation store with TTL expiration.
type Store struct {
	mu       sync.Mutex
	convos   map[string]*Conversation
	ttl      time.Duration
	maxTurns int
}

// NewStore creates a conversation store and starts a background cleanup goroutine.
func NewStore(ttl time.Duration, maxTurns int) *Store {
	s := &Store{
		convos:   make(map[string]*Conversation),
		ttl:      ttl,
		maxTurns: maxTurns,
	}
	go s.cleanup(1 * time.Minute)
	return s
}

// Create starts a new conversation and returns it.
func (s *Store) Create() *Conversation {
	s.mu.Lock()
	defer s.mu.Unlock()

	now := time.Now()
	c := &Conversation{
		ID:           newUUID(),
		Turns:        nil,
		CreatedAt:    now,
		LastAccessAt: now,
	}
	s.convos[c.ID] = c
	return c
}

// Get retrieves a conversation by ID, refreshing its last access time.
// Returns nil, false if the conversation does not exist or has expired.
func (s *Store) Get(id string) (*Conversation, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()

	c, ok := s.convos[id]
	if !ok {
		return nil, false
	}
	if time.Since(c.LastAccessAt) > s.ttl {
		delete(s.convos, id)
		return nil, false
	}
	c.LastAccessAt = time.Now()
	return c, true
}

// AddTurn appends a turn to an existing conversation, dropping the oldest
// turn if maxTurns is exceeded. Returns false if the conversation is not found.
func (s *Store) AddTurn(id string, turn Turn) bool {
	s.mu.Lock()
	defer s.mu.Unlock()

	c, ok := s.convos[id]
	if !ok {
		return false
	}
	c.Turns = append(c.Turns, turn)
	if len(c.Turns) > s.maxTurns {
		c.Turns = c.Turns[len(c.Turns)-s.maxTurns:]
	}
	c.LastAccessAt = time.Now()
	return true
}

// cleanup periodically removes expired conversations.
func (s *Store) cleanup(interval time.Duration) {
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for range ticker.C {
		s.mu.Lock()
		now := time.Now()
		for id, c := range s.convos {
			if now.Sub(c.LastAccessAt) > s.ttl {
				delete(s.convos, id)
			}
		}
		s.mu.Unlock()
	}
}

// newUUID generates a V4 UUID using crypto/rand.
func newUUID() string {
	var b [16]byte
	_, _ = rand.Read(b[:])
	b[6] = (b[6] & 0x0f) | 0x40 // version 4
	b[8] = (b[8] & 0x3f) | 0x80 // variant 10
	return fmt.Sprintf("%08x-%04x-%04x-%04x-%012x",
		b[0:4], b[4:6], b[6:8], b[8:10], b[10:16])
}
