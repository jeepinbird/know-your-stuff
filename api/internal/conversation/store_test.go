package conversation

import (
	"testing"
	"time"
)

func TestCreate(t *testing.T) {
	s := NewStore(5*time.Minute, 10)
	c := s.Create()

	if c.ID == "" {
		t.Fatal("expected non-empty ID")
	}
	if len(c.ID) != 36 {
		t.Fatalf("expected UUID format (36 chars), got %d: %s", len(c.ID), c.ID)
	}
	if len(c.Turns) != 0 {
		t.Fatalf("expected 0 turns, got %d", len(c.Turns))
	}
}

func TestGet_Found(t *testing.T) {
	s := NewStore(5*time.Minute, 10)
	c := s.Create()

	got, ok := s.Get(c.ID)
	if !ok {
		t.Fatal("expected to find conversation")
	}
	if got.ID != c.ID {
		t.Fatalf("expected ID %s, got %s", c.ID, got.ID)
	}
}

func TestGet_NotFound(t *testing.T) {
	s := NewStore(5*time.Minute, 10)

	_, ok := s.Get("nonexistent-id")
	if ok {
		t.Fatal("expected not found")
	}
}

func TestAddTurn(t *testing.T) {
	s := NewStore(5*time.Minute, 10)
	c := s.Create()

	ok := s.AddTurn(c.ID, Turn{
		Question: "What is Go?",
		Answer:   "A programming language.",
		Sources:  []string{"go.md"},
	})
	if !ok {
		t.Fatal("expected AddTurn to succeed")
	}

	got, _ := s.Get(c.ID)
	if len(got.Turns) != 1 {
		t.Fatalf("expected 1 turn, got %d", len(got.Turns))
	}
	if got.Turns[0].Question != "What is Go?" {
		t.Fatalf("unexpected question: %s", got.Turns[0].Question)
	}
}

func TestAddTurn_NotFound(t *testing.T) {
	s := NewStore(5*time.Minute, 10)

	ok := s.AddTurn("nonexistent", Turn{Question: "q", Answer: "a"})
	if ok {
		t.Fatal("expected AddTurn to return false for missing conversation")
	}
}

func TestMaxTurns(t *testing.T) {
	s := NewStore(5*time.Minute, 3)
	c := s.Create()

	for i := range 5 {
		s.AddTurn(c.ID, Turn{
			Question: "q" + string(rune('0'+i)),
			Answer:   "a",
		})
	}

	got, _ := s.Get(c.ID)
	if len(got.Turns) != 3 {
		t.Fatalf("expected 3 turns (max), got %d", len(got.Turns))
	}
	// Oldest turns should have been dropped
	if got.Turns[0].Question != "q2" {
		t.Fatalf("expected oldest kept turn to be q2, got %s", got.Turns[0].Question)
	}
}

func TestTTL_Expiration(t *testing.T) {
	s := NewStore(10*time.Millisecond, 10)
	c := s.Create()

	time.Sleep(50 * time.Millisecond)

	_, ok := s.Get(c.ID)
	if ok {
		t.Fatal("expected conversation to be expired")
	}
}

func TestGet_RefreshesLastAccess(t *testing.T) {
	s := NewStore(100*time.Millisecond, 10)
	c := s.Create()

	// Access repeatedly to keep it alive
	for range 5 {
		time.Sleep(30 * time.Millisecond)
		_, ok := s.Get(c.ID)
		if !ok {
			t.Fatal("expected conversation to still be alive after access")
		}
	}
	// Total elapsed: ~150ms, but TTL is 100ms — should still be alive because
	// each Get refreshes LastAccessAt
}

func TestUUID_Uniqueness(t *testing.T) {
	seen := make(map[string]bool)
	for range 1000 {
		id := newUUID()
		if seen[id] {
			t.Fatalf("duplicate UUID: %s", id)
		}
		seen[id] = true
	}
}
