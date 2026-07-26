/**
 * Re-export the chat-message type so App.tsx and ChatPanel share one source
 * of truth. This file avoids circular import between App.tsx and
 * ChatPanel.tsx (which would otherwise eat each other's tail).
 */
import type { ChatMessage } from "../components/ChatPanel";

export type { ChatMessage };
